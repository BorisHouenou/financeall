// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import "./GovernanceController.sol";
import "./KYCRegistry.sol";
import "./SettlementToken.sol";

/**
 * @title MarketPlace
 * @notice Delivery-vs-Payment (DvP) order matching engine for the Benin Tokenized Finance Platform.
 *
 *         Supports atomic DvP swaps between any registered asset token (BondToken,
 *         PropertySPV) and the SettlementToken (fXOF). All operations are:
 *         - KYC-gated (both participants must be ACTIVE in KYCRegistry)
 *         - Subject to circuit breakers (price deviation, net sell pressure)
 *         - Pausable by GovernanceController 2-of-3 multi-sig
 *
 *         Circuit breaker rules:
 *         1. Price deviation: if any trade price deviates >15% from the 24h rolling
 *            reference price for a given asset, auto-pause that asset's market
 *         2. Net sell pressure: if net sell orders exceed 30% of total outstanding
 *            supply in a 24h window, auto-pause that asset's market
 *
 * @dev Fully event-logged. Deployed on Hyperledger Besu IBFT 2.0.
 */
contract MarketPlace {
    // -------------------------------------------------------------------------
    // Enumerations
    // -------------------------------------------------------------------------

    enum OrderStatus {
        OPEN,
        MATCHED,
        CANCELLED,
        EXPIRED
    }

    // -------------------------------------------------------------------------
    // Structs
    // -------------------------------------------------------------------------

    struct Order {
        uint256 orderId;
        address trader;
        address assetToken;
        uint256 quantity;       // Number of asset tokens
        uint256 priceXOFFXOF;   // Price in fXOF per asset token (6-decimal micro-XOF)
        bool isBuy;             // true = buy order, false = sell order
        OrderStatus status;
        uint256 createdAt;
        uint256 expiresAt;
    }

    struct MarketState {
        bool circuitBreakerActive;  // Market-level circuit breaker for this asset
        uint256 referencePrice;     // 24h rolling reference price (fXOF per token)
        uint256 windowStart;        // Start of current 24h window (unix timestamp)
        uint256 windowVolumeSell;   // Cumulative sell volume in current window
        uint256 windowVolumeBuy;    // Cumulative buy volume in current window
        uint256 lastTradePrice;     // Price of last executed trade
        uint256 lastTradeTime;      // Timestamp of last executed trade
    }

    // -------------------------------------------------------------------------
    // Constants
    // -------------------------------------------------------------------------

    uint256 public constant ORDER_TTL = 7 days;
    uint256 public constant PRICE_DEVIATION_BPS = 1500;  // 15% in basis points
    uint256 public constant NET_SELL_THRESHOLD_BPS = 3000; // 30% in basis points
    uint256 public constant WINDOW_DURATION = 24 hours;
    uint256 public constant BPS_DENOMINATOR = 10000;

    // -------------------------------------------------------------------------
    // State Variables
    // -------------------------------------------------------------------------

    GovernanceController public immutable governance;
    KYCRegistry public immutable kycRegistry;
    SettlementToken public immutable settlementToken;

    /// @notice Global platform-level pause (separate from per-asset circuit breakers)
    bool public globalPaused;

    uint256 public orderCount;

    mapping(uint256 => Order) public orders;

    /// @notice Per-asset market state (circuit breaker, reference price, volume window)
    mapping(address => MarketState) public marketState;

    /// @notice Registered asset tokens (whitelist)
    mapping(address => bool) public registeredAssets;

    /// @notice Accumulated fees held in the contract (future use)
    mapping(address => uint256) public accumulatedFees;

    // -------------------------------------------------------------------------
    // Events
    // -------------------------------------------------------------------------

    event AssetRegistered(address indexed assetToken, address indexed registeredBy);
    event OrderPlaced(
        uint256 indexed orderId,
        address indexed trader,
        address indexed assetToken,
        uint256 quantity,
        uint256 priceXOFFXOF,
        bool isBuy
    );
    event OrderMatched(
        uint256 indexed buyOrderId,
        uint256 indexed sellOrderId,
        address indexed assetToken,
        address buyer,
        address seller,
        uint256 quantity,
        uint256 priceXOFFXOF,
        uint256 totalFXOF
    );
    event OrderCancelled(uint256 indexed orderId, address indexed by);
    event CircuitBreakerTriggered(
        address indexed assetToken,
        string reason,
        uint256 referencePrice,
        uint256 triggerPrice,
        uint256 timestamp
    );
    event CircuitBreakerReset(address indexed assetToken, address indexed by);
    event GlobalPauseSet(bool paused, address indexed by);
    event ReferencePriceUpdated(address indexed assetToken, uint256 newPrice);

    // -------------------------------------------------------------------------
    // Modifiers
    // -------------------------------------------------------------------------

    modifier onlyGovernance() {
        require(msg.sender == address(governance), "MarketPlace: caller is not GovernanceController");
        _;
    }

    modifier onlySigner() {
        require(governance.isSigner(msg.sender), "MarketPlace: caller is not a governance signer");
        _;
    }

    modifier platformActive() {
        require(!governance.isKillSwitchActive(), "MarketPlace: platform kill switch active");
        require(!governance.isPaused(address(this)), "MarketPlace: marketplace is paused");
        require(!globalPaused, "MarketPlace: marketplace globally paused");
        _;
    }

    modifier assetActive(address assetToken) {
        require(registeredAssets[assetToken], "MarketPlace: asset not registered");
        require(!marketState[assetToken].circuitBreakerActive, "MarketPlace: circuit breaker active for this asset");
        _;
    }

    modifier kycActive(address participant) {
        require(kycRegistry.isActive(participant), "MarketPlace: participant not KYC-active");
        _;
    }

    // -------------------------------------------------------------------------
    // Constructor
    // -------------------------------------------------------------------------

    constructor(
        address _governance,
        address _kycRegistry,
        address _settlementToken
    ) {
        require(_governance != address(0), "MarketPlace: zero governance");
        require(_kycRegistry != address(0), "MarketPlace: zero registry");
        require(_settlementToken != address(0), "MarketPlace: zero settlement token");

        governance = GovernanceController(_governance);
        kycRegistry = KYCRegistry(_kycRegistry);
        settlementToken = SettlementToken(_settlementToken);
    }

    // -------------------------------------------------------------------------
    // Asset Registration (Governance Signer)
    // -------------------------------------------------------------------------

    /**
     * @notice Register a new asset token for trading.
     *         Only governance signers (BCEAO, MoF, CommBancaire) can whitelist assets.
     * @param assetToken     Address of the asset token contract
     * @param initialPrice   Initial reference price in fXOF per token
     */
    function registerAsset(address assetToken, uint256 initialPrice)
        external
        onlySigner
    {
        require(assetToken != address(0), "MarketPlace: zero asset address");
        require(assetToken != address(settlementToken), "MarketPlace: cannot register settlement token");
        require(!registeredAssets[assetToken], "MarketPlace: asset already registered");
        require(initialPrice > 0, "MarketPlace: zero initial price");

        registeredAssets[assetToken] = true;
        MarketState storage ms = marketState[assetToken];
        ms.referencePrice = initialPrice;
        ms.windowStart = block.timestamp;
        ms.lastTradePrice = initialPrice;
        ms.lastTradeTime = block.timestamp;

        emit AssetRegistered(assetToken, msg.sender);
        emit ReferencePriceUpdated(assetToken, initialPrice);
    }

    // -------------------------------------------------------------------------
    // Order Placement
    // -------------------------------------------------------------------------

    /**
     * @notice Place a buy or sell order on the marketplace.
     *         Buy orders: trader must pre-approve fXOF (quantity * price) to MarketPlace
     *         Sell orders: trader must pre-approve assetToken (quantity) to MarketPlace
     *
     * @param assetToken  Asset token to buy or sell
     * @param quantity    Number of asset tokens
     * @param priceXOFFXOF Price in fXOF (6-decimal micro-XOF) per asset token
     * @param isBuy       true = buy order, false = sell order
     * @return orderId    The assigned order ID
     */
    function placeOrder(
        address assetToken,
        uint256 quantity,
        uint256 priceXOFFXOF,
        bool isBuy
    )
        external
        platformActive
        assetActive(assetToken)
        kycActive(msg.sender)
        returns (uint256 orderId)
    {
        require(quantity > 0, "MarketPlace: zero quantity");
        require(priceXOFFXOF > 0, "MarketPlace: zero price");

        uint256 totalFXOF = quantity * priceXOFFXOF;

        if (isBuy) {
            // Verify buyer has sufficient fXOF approved
            require(
                settlementToken.allowance(msg.sender, address(this)) >= totalFXOF,
                "MarketPlace: insufficient fXOF allowance for buy order"
            );
        } else {
            // Verify seller has sufficient asset tokens approved
            require(
                IERC20(assetToken).allowance(msg.sender, address(this)) >= quantity,
                "MarketPlace: insufficient asset allowance for sell order"
            );
            require(
                IERC20(assetToken).balanceOf(msg.sender) >= quantity,
                "MarketPlace: insufficient asset balance"
            );
        }

        orderId = orderCount++;
        orders[orderId] = Order({
            orderId: orderId,
            trader: msg.sender,
            assetToken: assetToken,
            quantity: quantity,
            priceXOFFXOF: priceXOFFXOF,
            isBuy: isBuy,
            status: OrderStatus.OPEN,
            createdAt: block.timestamp,
            expiresAt: block.timestamp + ORDER_TTL
        });

        emit OrderPlaced(orderId, msg.sender, assetToken, quantity, priceXOFFXOF, isBuy);
    }

    // -------------------------------------------------------------------------
    // Order Cancellation
    // -------------------------------------------------------------------------

    /**
     * @notice Cancel an open order. Only the original trader or GovernanceController can cancel.
     * @param orderId Order to cancel
     */
    function cancelOrder(uint256 orderId) external {
        require(orderId < orderCount, "MarketPlace: order does not exist");
        Order storage o = orders[orderId];
        require(
            msg.sender == o.trader || msg.sender == address(governance),
            "MarketPlace: not authorised to cancel"
        );
        require(o.status == OrderStatus.OPEN, "MarketPlace: order is not open");

        o.status = OrderStatus.CANCELLED;
        emit OrderCancelled(orderId, msg.sender);
    }

    // -------------------------------------------------------------------------
    // DvP Order Matching
    // -------------------------------------------------------------------------

    /**
     * @notice Execute a DvP match between a buy order and a sell order.
     *         Atomically transfers:
     *           - Asset tokens from seller to buyer
     *           - fXOF from buyer to seller
     *
     *         Circuit breaker checks are performed after execution.
     *         Price must match (buy price >= sell price; execution at buy price).
     *
     * @param buyOrderId   Order ID of the buy order
     * @param sellOrderId  Order ID of the sell order
     */
    function executeMatch(uint256 buyOrderId, uint256 sellOrderId)
        external
        platformActive
    {
        require(buyOrderId < orderCount && sellOrderId < orderCount, "MarketPlace: invalid order ID");
        require(buyOrderId != sellOrderId, "MarketPlace: cannot match order with itself");

        Order storage buyOrder = orders[buyOrderId];
        Order storage sellOrder = orders[sellOrderId];

        // Validate order states
        require(buyOrder.status == OrderStatus.OPEN, "MarketPlace: buy order not open");
        require(sellOrder.status == OrderStatus.OPEN, "MarketPlace: sell order not open");
        require(buyOrder.isBuy, "MarketPlace: buyOrderId is not a buy order");
        require(!sellOrder.isBuy, "MarketPlace: sellOrderId is not a sell order");

        // Asset token must match
        require(
            buyOrder.assetToken == sellOrder.assetToken,
            "MarketPlace: orders are for different assets"
        );

        address assetToken = buyOrder.assetToken;
        require(registeredAssets[assetToken], "MarketPlace: asset not registered");
        require(!marketState[assetToken].circuitBreakerActive, "MarketPlace: circuit breaker active");

        // Quantity must match
        require(buyOrder.quantity == sellOrder.quantity, "MarketPlace: quantity mismatch");

        // Price compatibility: buyer's price >= seller's ask
        require(buyOrder.priceXOFFXOF >= sellOrder.priceXOFFXOF, "MarketPlace: price mismatch");

        // Check order expiry
        require(block.timestamp <= buyOrder.expiresAt, "MarketPlace: buy order expired");
        require(block.timestamp <= sellOrder.expiresAt, "MarketPlace: sell order expired");

        // KYC check on both parties
        require(kycRegistry.isActive(buyOrder.trader), "MarketPlace: buyer not KYC-active");
        require(kycRegistry.isActive(sellOrder.trader), "MarketPlace: seller not KYC-active");

        uint256 quantity = buyOrder.quantity;
        uint256 executionPrice = buyOrder.priceXOFFXOF; // Execute at buy order price
        uint256 totalFXOF = quantity * executionPrice;

        // Mark orders as matched before external calls (reentrancy protection)
        buyOrder.status = OrderStatus.MATCHED;
        sellOrder.status = OrderStatus.MATCHED;

        // --- Atomic DvP Execution ---
        // 1. Transfer fXOF from buyer to seller
        require(
            settlementToken.allowance(buyOrder.trader, address(this)) >= totalFXOF,
            "MarketPlace: buyer fXOF allowance insufficient at execution"
        );
        settlementToken.transferFrom(buyOrder.trader, sellOrder.trader, totalFXOF);

        // 2. Transfer asset tokens from seller to buyer
        require(
            IERC20(assetToken).allowance(sellOrder.trader, address(this)) >= quantity,
            "MarketPlace: seller asset allowance insufficient at execution"
        );
        IERC20(assetToken).transferFrom(sellOrder.trader, buyOrder.trader, quantity);

        emit OrderMatched(
            buyOrderId,
            sellOrderId,
            assetToken,
            buyOrder.trader,
            sellOrder.trader,
            quantity,
            executionPrice,
            totalFXOF
        );

        // Update market state and check circuit breakers
        _updateMarketState(assetToken, executionPrice, quantity, false);
    }

    // -------------------------------------------------------------------------
    // Circuit Breaker Logic
    // -------------------------------------------------------------------------

    /**
     * @notice Update market state after a trade and evaluate circuit breaker conditions.
     * @param assetToken     Asset traded
     * @param tradePrice     Execution price in fXOF
     * @param quantity       Quantity sold
     * @param isSell         True if this was a sell-initiated trade
     */
    function _updateMarketState(
        address assetToken,
        uint256 tradePrice,
        uint256 quantity,
        bool isSell
    ) internal {
        MarketState storage ms = marketState[assetToken];

        // Roll over the 24h window if expired
        if (block.timestamp >= ms.windowStart + WINDOW_DURATION) {
            ms.windowStart = block.timestamp;
            ms.windowVolumeSell = 0;
            ms.windowVolumeBuy = 0;
            // Update reference price to last trade price at window rollover
            ms.referencePrice = ms.lastTradePrice;
            emit ReferencePriceUpdated(assetToken, ms.referencePrice);
        }

        // Accumulate sell volume (in executeMatch all trades come from sell side)
        ms.windowVolumeSell += quantity;

        ms.lastTradePrice = tradePrice;
        ms.lastTradeTime = block.timestamp;

        // --- Circuit Breaker Check 1: Price Deviation > 15% ---
        uint256 refPrice = ms.referencePrice;
        if (refPrice > 0) {
            uint256 deviation;
            if (tradePrice > refPrice) {
                deviation = ((tradePrice - refPrice) * BPS_DENOMINATOR) / refPrice;
            } else {
                deviation = ((refPrice - tradePrice) * BPS_DENOMINATOR) / refPrice;
            }
            if (deviation > PRICE_DEVIATION_BPS) {
                ms.circuitBreakerActive = true;
                emit CircuitBreakerTriggered(
                    assetToken,
                    "PRICE_DEVIATION_EXCEEDED",
                    refPrice,
                    tradePrice,
                    block.timestamp
                );
                return;
            }
        }

        // --- Circuit Breaker Check 2: Net Sell Volume > 30% of Supply ---
        uint256 totalSupply = IERC20(assetToken).totalSupply();
        if (totalSupply > 0) {
            uint256 sellPressureBps = (ms.windowVolumeSell * BPS_DENOMINATOR) / totalSupply;
            if (sellPressureBps > NET_SELL_THRESHOLD_BPS) {
                ms.circuitBreakerActive = true;
                emit CircuitBreakerTriggered(
                    assetToken,
                    "NET_SELL_PRESSURE_EXCEEDED",
                    refPrice,
                    tradePrice,
                    block.timestamp
                );
            }
        }
    }

    // -------------------------------------------------------------------------
    // Circuit Breaker Reset (Governance)
    // -------------------------------------------------------------------------

    /**
     * @notice Reset the circuit breaker for an asset after investigation.
     *         Only GovernanceController (after 2-of-3 multi-sig unpause) can reset.
     */
    function resetCircuitBreaker(address assetToken) external onlyGovernance {
        require(registeredAssets[assetToken], "MarketPlace: asset not registered");
        MarketState storage ms = marketState[assetToken];
        require(ms.circuitBreakerActive, "MarketPlace: circuit breaker not active");

        ms.circuitBreakerActive = false;
        ms.windowStart = block.timestamp;
        ms.windowVolumeSell = 0;
        ms.windowVolumeBuy = 0;
        // Reference price reset to last trade price
        ms.referencePrice = ms.lastTradePrice;

        emit CircuitBreakerReset(assetToken, msg.sender);
    }

    // -------------------------------------------------------------------------
    // Global Pause (Governance)
    // -------------------------------------------------------------------------

    /**
     * @notice Set or clear the global pause flag.
     *         Can be called directly by GovernanceController (after proposal execution).
     */
    function setGlobalPause(bool _paused) external onlyGovernance {
        globalPaused = _paused;
        emit GlobalPauseSet(_paused, msg.sender);
    }

    // -------------------------------------------------------------------------
    // View Functions
    // -------------------------------------------------------------------------

    function getOrder(uint256 orderId) external view returns (Order memory) {
        require(orderId < orderCount, "MarketPlace: order does not exist");
        return orders[orderId];
    }

    function getMarketState(address assetToken)
        external
        view
        returns (
            bool circuitBreakerActive,
            uint256 referencePrice,
            uint256 windowStart,
            uint256 windowVolumeSell,
            uint256 lastTradePrice,
            uint256 lastTradeTime
        )
    {
        MarketState storage ms = marketState[assetToken];
        return (
            ms.circuitBreakerActive,
            ms.referencePrice,
            ms.windowStart,
            ms.windowVolumeSell,
            ms.lastTradePrice,
            ms.lastTradeTime
        );
    }

    function isAssetRegistered(address assetToken) external view returns (bool) {
        return registeredAssets[assetToken];
    }

    function isCircuitBreakerActive(address assetToken) external view returns (bool) {
        return marketState[assetToken].circuitBreakerActive;
    }

    /**
     * @notice Check if a proposed trade price would trigger the circuit breaker
     * @param assetToken Asset to check
     * @param proposedPrice Price to evaluate
     * @return wouldTrigger True if price would trigger the breaker
     * @return deviationBps Calculated deviation in basis points
     */
    function wouldTriggerPriceBreaker(address assetToken, uint256 proposedPrice)
        external
        view
        returns (bool wouldTrigger, uint256 deviationBps)
    {
        uint256 refPrice = marketState[assetToken].referencePrice;
        if (refPrice == 0) return (false, 0);

        if (proposedPrice > refPrice) {
            deviationBps = ((proposedPrice - refPrice) * BPS_DENOMINATOR) / refPrice;
        } else {
            deviationBps = ((refPrice - proposedPrice) * BPS_DENOMINATOR) / refPrice;
        }
        wouldTrigger = deviationBps > PRICE_DEVIATION_BPS;
    }
}

// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import "./GovernanceController.sol";
import "./KYCRegistry.sol";
import "./SettlementToken.sol";

/**
 * @title BondToken
 * @notice Tokenized government bond instrument for the Benin Tokenized Finance Platform.
 *
 *         Bond economics:
 *         - Each token represents one bond unit (faceValue XOF)
 *         - Coupon is paid periodically in SettlementTokens (fXOF) to all token holders
 *         - At maturity, bond tokens are burned and face value returned in fXOF
 *         - Issued exclusively by the Ministry of Finance (MoF) address
 *
 *         The contract maintains a holder registry for pro-rata distributions.
 *         When holder count grows large, off-chain batching may be required  - 
 *         the contract supports batch coupon payment as a gas optimization.
 *
 * @dev ERC-20 compatible. Deploys on Hyperledger Besu IBFT 2.0.
 */
contract BondToken is ERC20 {
    // -------------------------------------------------------------------------
    // State Variables
    // -------------------------------------------------------------------------

    GovernanceController public immutable governance;
    KYCRegistry public immutable kycRegistry;
    SettlementToken public immutable settlementToken;

    /// @notice Unique bond series identifier (e.g. keccak256("OAT-BJ-2025-Q3"))
    bytes32 public immutable issuerId;

    /// @notice Face value per bond token, in XOF (whole units, no decimals here)
    uint256 public immutable faceValue;

    /// @notice Annual coupon rate in basis points (e.g. 650 = 6.50%)
    uint256 public immutable couponRateBps;

    /// @notice Unix timestamp of bond maturity date
    uint256 public immutable maturityDate;

    /// @notice Has the bond been redeemed at maturity?
    bool public maturityRedeemed;

    /// @notice Coupon payment counter
    uint256 public couponPaymentCount;

    /// @notice Holder registry  -  maintained for pro-rata distributions
    address[] private _holders;
    mapping(address => bool) private _isHolder;

    /// @notice Frozen accounts (via GovernanceController)
    mapping(address => bool) private _frozen;

    // -------------------------------------------------------------------------
    // Events
    // -------------------------------------------------------------------------

    event BondIssued(address indexed to, uint256 quantity, address indexed issuedBy);
    event CouponPaid(uint256 indexed paymentNumber, uint256 totalAmount, uint256 timestamp);
    event MaturityRedemption(uint256 totalBondsBurned, uint256 totalFaceValuePaid, uint256 timestamp);
    event ForceRedeemed(address indexed holder, uint256 bondAmount, uint256 settlementAmount);
    event AccountFrozen(address indexed account, address indexed frozenBy);
    event AccountUnfrozen(address indexed account, address indexed unfrozenBy);

    // -------------------------------------------------------------------------
    // Modifiers
    // -------------------------------------------------------------------------

    modifier onlyMoF() {
        require(
            msg.sender == governance.mof(),
            "BondToken: caller is not Ministry of Finance"
        );
        _;
    }

    modifier onlyGovernance() {
        require(
            msg.sender == address(governance),
            "BondToken: caller is not GovernanceController"
        );
        _;
    }

    modifier platformActive() {
        require(!governance.isKillSwitchActive(), "BondToken: platform kill switch active");
        require(!governance.isPaused(address(this)), "BondToken: bond contract is paused");
        _;
    }

    modifier notMatured() {
        require(!maturityRedeemed, "BondToken: bond has already been redeemed at maturity");
        _;
    }

    // -------------------------------------------------------------------------
    // Constructor
    // -------------------------------------------------------------------------

    /**
     * @param _governance       GovernanceController address
     * @param _kycRegistry      KYCRegistry address
     * @param _settlementToken  SettlementToken (fXOF) address
     * @param _issuerId         Bond series identifier bytes32
     * @param _faceValue        Face value per bond in XOF (whole units)
     * @param _couponRateBps    Annual coupon rate in basis points
     * @param _maturityDate     Unix timestamp of maturity
     * @param name_             ERC-20 token name (e.g. "Benin OAT 2025-Q3")
     * @param symbol_           ERC-20 token symbol (e.g. "OAT-BJ-25Q3")
     */
    constructor(
        address _governance,
        address _kycRegistry,
        address _settlementToken,
        bytes32 _issuerId,
        uint256 _faceValue,
        uint256 _couponRateBps,
        uint256 _maturityDate,
        string memory name_,
        string memory symbol_
    ) ERC20(name_, symbol_) {
        require(_governance != address(0), "BondToken: zero governance");
        require(_kycRegistry != address(0), "BondToken: zero registry");
        require(_settlementToken != address(0), "BondToken: zero settlement token");
        require(_issuerId != bytes32(0), "BondToken: empty issuer ID");
        require(_faceValue > 0, "BondToken: zero face value");
        require(_couponRateBps > 0 && _couponRateBps <= 10000, "BondToken: invalid coupon rate");
        require(_maturityDate > block.timestamp, "BondToken: maturity must be in future");

        governance = GovernanceController(_governance);
        kycRegistry = KYCRegistry(_kycRegistry);
        settlementToken = SettlementToken(_settlementToken);
        issuerId = _issuerId;
        faceValue = _faceValue;
        couponRateBps = _couponRateBps;
        maturityDate = _maturityDate;
    }

    // -------------------------------------------------------------------------
    // ERC-20 Overrides
    // -------------------------------------------------------------------------

    /// @notice Bond tokens are indivisible  -  0 decimals (1 token = 1 bond unit)
    function decimals() public pure override returns (uint8) {
        return 0;
    }

    // -------------------------------------------------------------------------
    // Bond Issuance (MoF Only)
    // -------------------------------------------------------------------------

    /**
     * @notice Issue bond tokens to an investor address.
     *         Represents primary market bond allocation.
     * @param to       Investor address
     * @param quantity Number of bond tokens (= number of bond units)
     */
    function issueBond(address to, uint256 quantity)
        external
        onlyMoF
        platformActive
        notMatured
    {
        require(to != address(0), "BondToken: issue to zero address");
        require(quantity > 0, "BondToken: zero quantity");
        require(kycRegistry.isActive(to), "BondToken: recipient not KYC-active");
        require(!_frozen[to], "BondToken: recipient account is frozen");

        _mint(to, quantity);
        _addHolder(to);
        emit BondIssued(to, quantity, msg.sender);
    }

    // -------------------------------------------------------------------------
    // Coupon Payment
    // -------------------------------------------------------------------------

    /**
     * @notice Pay coupon to all current bond holders pro-rata.
     *         The coupon amount is calculated as:
     *           totalCoupon = totalSupply * faceValue * couponRateBps / 10000
     *         This represents one annual coupon period. For semi-annual,
     *         the caller should pass half the rate.
     *
     *         The SettlementToken allowance must be pre-approved by the MoF
     *         address to this contract before calling.
     *
     * @dev For large holder sets (>500), use payCouponBatch to avoid gas limits.
     */
    function payCoupon()
        external
        onlyMoF
        platformActive
        notMatured
    {
        uint256 supply = totalSupply();
        require(supply > 0, "BondToken: no bonds outstanding");

        // Total coupon = supply (bonds) * faceValue (XOF/bond) * rate / 10000
        // Convert to fXOF micro-units (6 decimals): multiply by 1e6
        uint256 totalCouponXOF = (supply * faceValue * couponRateBps) / 10000;
        uint256 totalCouponFXOF = totalCouponXOF * 1e6;

        require(
            settlementToken.allowance(msg.sender, address(this)) >= totalCouponFXOF,
            "BondToken: insufficient fXOF allowance for coupon payment"
        );

        couponPaymentCount++;
        uint256 holdersLen = _holders.length;

        for (uint256 i = 0; i < holdersLen; ) {
            address holder = _holders[i];
            uint256 holderBalance = balanceOf(holder);
            if (holderBalance > 0 && !_frozen[holder] && kycRegistry.isActive(holder)) {
                uint256 holderShare = (holderBalance * totalCouponFXOF) / supply;
                if (holderShare > 0) {
                    settlementToken.transferFrom(msg.sender, holder, holderShare);
                }
            }
            unchecked { ++i; }
        }

        emit CouponPaid(couponPaymentCount, totalCouponFXOF, block.timestamp);
    }

    /**
     * @notice Pay coupon to a batch of holders (gas-efficient for large registries)
     * @param holderIndices Array of indices into the _holders array
     * @param totalCouponFXOF Total fXOF to distribute across this batch
     */
    function payCouponBatch(
        uint256[] calldata holderIndices,
        uint256 totalCouponFXOF
    )
        external
        onlyMoF
        platformActive
        notMatured
    {
        require(totalCouponFXOF > 0, "BondToken: zero coupon amount");
        uint256 supply = totalSupply();
        require(supply > 0, "BondToken: no bonds outstanding");

        require(
            settlementToken.allowance(msg.sender, address(this)) >= totalCouponFXOF,
            "BondToken: insufficient fXOF allowance"
        );

        for (uint256 i = 0; i < holderIndices.length; ) {
            uint256 idx = holderIndices[i];
            require(idx < _holders.length, "BondToken: invalid holder index");
            address holder = _holders[idx];
            uint256 holderBalance = balanceOf(holder);
            if (holderBalance > 0 && !_frozen[holder] && kycRegistry.isActive(holder)) {
                uint256 holderShare = (holderBalance * totalCouponFXOF) / supply;
                if (holderShare > 0) {
                    settlementToken.transferFrom(msg.sender, holder, holderShare);
                }
            }
            unchecked { ++i; }
        }
    }

    // -------------------------------------------------------------------------
    // Maturity Redemption
    // -------------------------------------------------------------------------

    /**
     * @notice Redeem all bonds at maturity. Burns all bond tokens and pays
     *         face value in fXOF to each holder.
     *         Callable by anyone after maturityDate.
     *
     *         MoF must pre-approve SettlementToken allowance:
     *           totalFaceValue = totalSupply * faceValue * 1e6 fXOF
     *
     * @dev MoF must be the one granting the allowance and calling this.
     */
    function redeemAtMaturity()
        external
        onlyMoF
        platformActive
        notMatured
    {
        require(block.timestamp >= maturityDate, "BondToken: bond has not matured yet");

        uint256 supply = totalSupply();
        require(supply > 0, "BondToken: no bonds to redeem");

        uint256 totalFaceValueFXOF = supply * faceValue * 1e6;

        require(
            settlementToken.allowance(msg.sender, address(this)) >= totalFaceValueFXOF,
            "BondToken: insufficient fXOF allowance for redemption"
        );

        maturityRedeemed = true;

        uint256 holdersLen = _holders.length;
        uint256 totalBurned = 0;
        uint256 totalPaid = 0;

        for (uint256 i = 0; i < holdersLen; ) {
            address holder = _holders[i];
            uint256 holderBalance = balanceOf(holder);
            if (holderBalance > 0) {
                uint256 paymentFXOF = holderBalance * faceValue * 1e6;
                // Pay face value in fXOF
                settlementToken.transferFrom(msg.sender, holder, paymentFXOF);
                // Burn holder's bond tokens
                _burn(holder, holderBalance);
                totalBurned += holderBalance;
                totalPaid += paymentFXOF;
            }
            unchecked { ++i; }
        }

        emit MaturityRedemption(totalBurned, totalPaid, block.timestamp);
    }

    // -------------------------------------------------------------------------
    // Force Redeem (GovernanceController Only)
    // -------------------------------------------------------------------------

    /**
     * @notice Force redeem a specific holder's bonds (regulatory action).
     *         Burns holder's bond tokens and pays face value in fXOF.
     *         GovernanceController must have ensured SettlementToken allowance from MoF.
     * @param holder The holder to force-redeem
     */
    function forceRedeem(address holder) external onlyGovernance {
        require(holder != address(0), "BondToken: zero address");
        uint256 holderBalance = balanceOf(holder);
        require(holderBalance > 0, "BondToken: holder has no bonds");

        uint256 paymentFXOF = holderBalance * faceValue * 1e6;

        // Governance must pre-fund or hold fXOF for this operation
        // The MoF should have approved governance to draw fXOF for this purpose
        settlementToken.transferFrom(governance.mof(), holder, paymentFXOF);
        _burn(holder, holderBalance);

        emit ForceRedeemed(holder, holderBalance, paymentFXOF);
    }

    // -------------------------------------------------------------------------
    // Freeze Controls (GovernanceController Only)
    // -------------------------------------------------------------------------

    function freeze(address account) external onlyGovernance {
        require(account != address(0), "BondToken: zero address");
        require(!_frozen[account], "BondToken: already frozen");
        _frozen[account] = true;
        emit AccountFrozen(account, msg.sender);
    }

    function unfreeze(address account) external onlyGovernance {
        require(account != address(0), "BondToken: zero address");
        require(_frozen[account], "BondToken: not frozen");
        _frozen[account] = false;
        emit AccountUnfrozen(account, msg.sender);
    }

    // -------------------------------------------------------------------------
    // View Functions
    // -------------------------------------------------------------------------

    function isFrozen(address account) external view returns (bool) {
        return _frozen[account];
    }

    function getHolders() external view returns (address[] memory) {
        return _holders;
    }

    function holderCount() external view returns (uint256) {
        return _holders.length;
    }

    function isMatured() external view returns (bool) {
        return block.timestamp >= maturityDate;
    }

    // -------------------------------------------------------------------------
    // Internal Helpers
    // -------------------------------------------------------------------------

    function _addHolder(address account) internal {
        if (!_isHolder[account] && account != address(0)) {
            _isHolder[account] = true;
            _holders.push(account);
        }
    }

    // -------------------------------------------------------------------------
    // Internal Transfer Hook  -  KYC and Freeze Gate
    // -------------------------------------------------------------------------

    /**
     * @notice Override ERC-20 _update to enforce KYC and freeze checks on transfers.
     */
    function _update(address from, address to, uint256 amount)
        internal
        override
    {
        if (!governance.isKillSwitchActive() && !governance.isPaused(address(this))) {
            if (from != address(0) && to != address(0)) {
                require(!_frozen[from], "BondToken: sender account is frozen");
                require(!_frozen[to], "BondToken: recipient account is frozen");
                require(kycRegistry.isActive(from), "BondToken: sender not KYC-active");
                require(kycRegistry.isActive(to), "BondToken: recipient not KYC-active");
            }
        }
        super._update(from, to, amount);

        // Track new holders on transfer/mint
        if (to != address(0)) {
            _addHolder(to);
        }
    }
}

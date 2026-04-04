// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import "./GovernanceController.sol";
import "./KYCRegistry.sol";
import "./SettlementToken.sol";

/**
 * @title PropertySPV
 * @notice Fractional real estate tokenization contract for the Benin Tokenized Finance Platform.
 *
 *         Each PropertySPV represents a single property (or portfolio tranche)
 *         registered in the Agence Nationale du Cadastre (ANC) land registry.
 *
 *         - Shares represent fractional ownership (ERC-20 tokens)
 *         - Dividend distribution in fXOF pro-rata to all holders
 *         - Property value can be updated by the operator (licensed appraiser)
 *         - GovernanceController can force liquidation under court order
 *         - KYC mandatory on all transfers
 *
 * @dev ERC-20 compatible. Maintains a full holder registry for dividend distribution.
 */
contract PropertySPV is ERC20 {
    // -------------------------------------------------------------------------
    // State Variables
    // -------------------------------------------------------------------------

    GovernanceController public immutable governance;
    KYCRegistry public immutable kycRegistry;
    SettlementToken public immutable settlementToken;

    /// @notice ANC (Agence Nationale du Cadastre) registry reference
    bytes32 public immutable propertyId;

    /// @notice Current appraised property value in XOF
    uint256 public propertyValueXOF;

    /// @notice Licensed operator (property manager / licensed appraiser)
    address public operator;

    /// @notice Total shares issued (set at creation, ERC-20 totalSupply)
    /// @dev Declared separately for clarity; equals ERC-20 totalSupply
    uint256 public totalShares;

    /// @notice Holder registry for dividend distribution
    address[] private _holders;
    mapping(address => bool) private _isHolder;

    /// @notice Frozen accounts (GovernanceController only)
    mapping(address => bool) private _frozen;

    /// @notice Dividend distribution counter
    uint256 public dividendCount;

    // -------------------------------------------------------------------------
    // Events
    // -------------------------------------------------------------------------

    event SharesIssued(address indexed to, uint256 amount, address indexed issuedBy);
    event DividendDistributed(uint256 indexed distributionId, uint256 totalAmountFXOF, uint256 timestamp);
    event PropertyValueUpdated(uint256 oldValueXOF, uint256 newValueXOF, address indexed updatedBy);
    event ForceLiquidated(address indexed holder, uint256 sharesLiquidated, address indexed recipient, address indexed by);
    event AccountFrozen(address indexed account, address indexed frozenBy);
    event AccountUnfrozen(address indexed account, address indexed unfrozenBy);
    event OperatorUpdated(address indexed oldOperator, address indexed newOperator);

    // -------------------------------------------------------------------------
    // Modifiers
    // -------------------------------------------------------------------------

    modifier onlyOperator() {
        require(msg.sender == operator, "PropertySPV: caller is not the operator");
        _;
    }

    modifier onlyGovernance() {
        require(msg.sender == address(governance), "PropertySPV: caller is not GovernanceController");
        _;
    }

    modifier platformActive() {
        require(!governance.isKillSwitchActive(), "PropertySPV: platform kill switch active");
        require(!governance.isPaused(address(this)), "PropertySPV: SPV is paused");
        _;
    }

    // -------------------------------------------------------------------------
    // Constructor
    // -------------------------------------------------------------------------

    /**
     * @param _governance       GovernanceController address
     * @param _kycRegistry      KYCRegistry address
     * @param _settlementToken  SettlementToken (fXOF) address
     * @param _propertyId       ANC registry reference (bytes32)
     * @param _propertyValueXOF Initial appraised value in XOF
     * @param _operator         Licensed operator address
     * @param _initialHolders   Initial shareholder addresses
     * @param _initialShares    Initial share amounts (parallel array to _initialHolders)
     * @param name_             ERC-20 token name (e.g. "Cotonou Office Tower A")
     * @param symbol_           ERC-20 token symbol (e.g. "SPV-COT-A")
     */
    constructor(
        address _governance,
        address _kycRegistry,
        address _settlementToken,
        bytes32 _propertyId,
        uint256 _propertyValueXOF,
        address _operator,
        address[] memory _initialHolders,
        uint256[] memory _initialShares,
        string memory name_,
        string memory symbol_
    ) ERC20(name_, symbol_) {
        require(_governance != address(0), "PropertySPV: zero governance");
        require(_kycRegistry != address(0), "PropertySPV: zero registry");
        require(_settlementToken != address(0), "PropertySPV: zero settlement token");
        require(_propertyId != bytes32(0), "PropertySPV: empty property ID");
        require(_propertyValueXOF > 0, "PropertySPV: zero property value");
        require(_operator != address(0), "PropertySPV: zero operator");
        require(_initialHolders.length == _initialShares.length, "PropertySPV: array length mismatch");

        governance = GovernanceController(_governance);
        kycRegistry = KYCRegistry(_kycRegistry);
        settlementToken = SettlementToken(_settlementToken);
        propertyId = _propertyId;
        propertyValueXOF = _propertyValueXOF;
        operator = _operator;

        // Mint initial shares to initial holders
        uint256 total = 0;
        for (uint256 i = 0; i < _initialHolders.length; ) {
            require(_initialHolders[i] != address(0), "PropertySPV: zero holder address");
            require(_initialShares[i] > 0, "PropertySPV: zero share allocation");
            _mint(_initialHolders[i], _initialShares[i]);
            _addHolder(_initialHolders[i]);
            total += _initialShares[i];
            unchecked { ++i; }
        }
        totalShares = total;
    }

    // -------------------------------------------------------------------------
    // ERC-20 Overrides
    // -------------------------------------------------------------------------

    /// @notice Shares use 0 decimals  -  each token = one fractional share unit
    function decimals() public pure override returns (uint8) {
        return 0;
    }

    // -------------------------------------------------------------------------
    // Dividend Distribution (Operator)
    // -------------------------------------------------------------------------

    /**
     * @notice Distribute rental income or other dividends to all shareholders pro-rata.
     *         The operator must pre-approve SettlementToken allowance to this contract.
     *
     * @param totalAmountFXOF Total fXOF to distribute (in micro-XOF, 6 decimals)
     */
    function distributeDividend(uint256 totalAmountFXOF)
        external
        onlyOperator
        platformActive
    {
        require(totalAmountFXOF > 0, "PropertySPV: zero dividend amount");
        uint256 supply = totalSupply();
        require(supply > 0, "PropertySPV: no shares outstanding");

        require(
            settlementToken.allowance(msg.sender, address(this)) >= totalAmountFXOF,
            "PropertySPV: insufficient fXOF allowance for dividend"
        );

        dividendCount++;
        uint256 holdersLen = _holders.length;

        for (uint256 i = 0; i < holdersLen; ) {
            address holder = _holders[i];
            uint256 holderBalance = balanceOf(holder);
            if (holderBalance > 0 && !_frozen[holder] && kycRegistry.isActive(holder)) {
                uint256 holderShare = (holderBalance * totalAmountFXOF) / supply;
                if (holderShare > 0) {
                    settlementToken.transferFrom(msg.sender, holder, holderShare);
                }
            }
            unchecked { ++i; }
        }

        emit DividendDistributed(dividendCount, totalAmountFXOF, block.timestamp);
    }

    /**
     * @notice Distribute dividends in batches (gas-efficient for large holder sets)
     * @param holderIndices Indices into the _holders array
     * @param totalAmountFXOF Total fXOF approved for this batch
     */
    function distributeDividendBatch(
        uint256[] calldata holderIndices,
        uint256 totalAmountFXOF
    )
        external
        onlyOperator
        platformActive
    {
        require(totalAmountFXOF > 0, "PropertySPV: zero dividend amount");
        uint256 supply = totalSupply();
        require(supply > 0, "PropertySPV: no shares outstanding");
        require(
            settlementToken.allowance(msg.sender, address(this)) >= totalAmountFXOF,
            "PropertySPV: insufficient fXOF allowance"
        );

        for (uint256 i = 0; i < holderIndices.length; ) {
            uint256 idx = holderIndices[i];
            require(idx < _holders.length, "PropertySPV: invalid holder index");
            address holder = _holders[idx];
            uint256 holderBalance = balanceOf(holder);
            if (holderBalance > 0 && !_frozen[holder] && kycRegistry.isActive(holder)) {
                uint256 holderShare = (holderBalance * totalAmountFXOF) / supply;
                if (holderShare > 0) {
                    settlementToken.transferFrom(msg.sender, holder, holderShare);
                }
            }
            unchecked { ++i; }
        }
    }

    // -------------------------------------------------------------------------
    // Property Value Update (Operator Only)
    // -------------------------------------------------------------------------

    /**
     * @notice Update the appraised property value (licensed appraiser / operator)
     * @param newValueXOF New appraised value in XOF
     */
    function updatePropertyValue(uint256 newValueXOF)
        external
        onlyOperator
        platformActive
    {
        require(newValueXOF > 0, "PropertySPV: zero property value");
        uint256 old = propertyValueXOF;
        propertyValueXOF = newValueXOF;
        emit PropertyValueUpdated(old, newValueXOF, msg.sender);
    }

    // -------------------------------------------------------------------------
    // Force Liquidation (GovernanceController Under Court Order)
    // -------------------------------------------------------------------------

    /**
     * @notice Force-liquidate a holder's shares, transferring them to a recipient.
     *         Used under court order (property seizure, insolvency proceedings).
     *         Bypasses KYC checks  -  GovernanceController bears legal responsibility.
     * @param holder    Address whose shares to liquidate
     * @param recipient Address to receive the liquidated shares
     */
    function forceLiquidate(address holder, address recipient)
        external
        onlyGovernance
    {
        require(holder != address(0), "PropertySPV: zero holder address");
        require(recipient != address(0), "PropertySPV: zero recipient address");
        uint256 holderBalance = balanceOf(holder);
        require(holderBalance > 0, "PropertySPV: holder has no shares");

        _transfer(holder, recipient, holderBalance);
        _addHolder(recipient);

        emit ForceLiquidated(holder, holderBalance, recipient, msg.sender);
    }

    // -------------------------------------------------------------------------
    // Freeze Controls (GovernanceController Only)
    // -------------------------------------------------------------------------

    function freeze(address account) external onlyGovernance {
        require(account != address(0), "PropertySPV: zero address");
        require(!_frozen[account], "PropertySPV: already frozen");
        _frozen[account] = true;
        emit AccountFrozen(account, msg.sender);
    }

    function unfreeze(address account) external onlyGovernance {
        require(account != address(0), "PropertySPV: zero address");
        require(_frozen[account], "PropertySPV: not frozen");
        _frozen[account] = false;
        emit AccountUnfrozen(account, msg.sender);
    }

    // -------------------------------------------------------------------------
    // Operator Management
    // -------------------------------------------------------------------------

    function updateOperator(address newOperator) external onlyGovernance {
        require(newOperator != address(0), "PropertySPV: zero operator");
        address old = operator;
        operator = newOperator;
        emit OperatorUpdated(old, newOperator);
    }

    // -------------------------------------------------------------------------
    // View Functions
    // -------------------------------------------------------------------------

    function getHolders() external view returns (address[] memory) {
        return _holders;
    }

    function holderCount() external view returns (uint256) {
        return _holders.length;
    }

    function isFrozen(address account) external view returns (bool) {
        return _frozen[account];
    }

    /**
     * @notice Compute the XOF value of a given number of shares
     * @param shares Number of shares
     */
    function shareValue(uint256 shares) external view returns (uint256) {
        uint256 supply = totalSupply();
        if (supply == 0) return 0;
        return (shares * propertyValueXOF) / supply;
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

    function _update(address from, address to, uint256 amount)
        internal
        override
    {
        if (!governance.isKillSwitchActive() && !governance.isPaused(address(this))) {
            if (from != address(0) && to != address(0)) {
                require(!_frozen[from], "PropertySPV: sender account is frozen");
                require(!_frozen[to], "PropertySPV: recipient account is frozen");
                require(kycRegistry.isActive(from), "PropertySPV: sender not KYC-active");
                require(kycRegistry.isActive(to), "PropertySPV: recipient not KYC-active");
            }
        }
        super._update(from, to, amount);

        // Track new holders
        if (to != address(0)) {
            _addHolder(to);
        }
    }
}

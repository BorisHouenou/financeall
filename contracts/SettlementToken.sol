// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import "./GovernanceController.sol";
import "./KYCRegistry.sol";

/**
 * @title SettlementToken
 * @notice ERC-20 tokenized CFA franc (XOF) deposit instrument.
 *         1 token = 1 XOF. Uses 6 decimal places for DvP sub-unit precision.
 *
 *         Key regulatory constraints:
 *         - Only the designated issuing bank (BCEAO-licensed) may mint or burn
 *         - GovernanceController may freeze accounts (regulatory freeze)
 *         - Both sender and recipient must pass KYCRegistry.isActive() on transfer
 *         - Platform-level pause propagated from GovernanceController
 *
 * @dev Deployed on Hyperledger Besu IBFT 2.0. EVM-compatible.
 */
contract SettlementToken is ERC20 {
    // -------------------------------------------------------------------------
    // State Variables
    // -------------------------------------------------------------------------

    GovernanceController public immutable governance;
    KYCRegistry public immutable kycRegistry;

    /// @notice The issuing bank address (BCEAO-licensed commercial bank or central bank)
    address public issuingBank;

    /// @notice Frozen accounts (regulatory freeze  -  not KYC suspend)
    mapping(address => bool) private _frozen;

    /// @dev Set to true during governanceForceTransfer to bypass _update checks.
    bool private _governanceTransferActive;

    // -------------------------------------------------------------------------
    // Events
    // -------------------------------------------------------------------------

    event Mint(address indexed to, uint256 amount, address indexed issuedBy);
    event Burn(address indexed from, uint256 amount, address indexed burnedBy);
    event AccountFrozen(address indexed account, address indexed frozenBy);
    event AccountUnfrozen(address indexed account, address indexed unfrozenBy);
    event IssuingBankUpdated(address indexed oldBank, address indexed newBank);
    event ForceTransferExecuted(address indexed from, address indexed to, uint256 amount);

    // -------------------------------------------------------------------------
    // Modifiers
    // -------------------------------------------------------------------------

    modifier onlyIssuingBank() {
        require(msg.sender == issuingBank, "SettlementToken: caller is not the issuing bank");
        _;
    }

    modifier onlyGovernance() {
        require(msg.sender == address(governance), "SettlementToken: caller is not GovernanceController");
        _;
    }

    modifier notFrozen(address account) {
        require(!_frozen[account], "SettlementToken: account is frozen");
        _;
    }

    modifier platformActive() {
        require(!governance.isKillSwitchActive(), "SettlementToken: platform kill switch active");
        require(!governance.isPaused(address(this)), "SettlementToken: token contract is paused");
        _;
    }

    // -------------------------------------------------------------------------
    // Constructor
    // -------------------------------------------------------------------------

    /**
     * @param _governance   GovernanceController contract address
     * @param _kycRegistry  KYCRegistry contract address
     * @param _issuingBank  Address of the BCEAO-licensed issuing institution
     */
    constructor(
        address _governance,
        address _kycRegistry,
        address _issuingBank
    ) ERC20("Financeall XOF", "fXOF") {
        require(_governance != address(0), "SettlementToken: zero governance address");
        require(_kycRegistry != address(0), "SettlementToken: zero registry address");
        require(_issuingBank != address(0), "SettlementToken: zero bank address");

        governance = GovernanceController(_governance);
        kycRegistry = KYCRegistry(_kycRegistry);
        issuingBank = _issuingBank;
    }

    // -------------------------------------------------------------------------
    // ERC-20 Overrides
    // -------------------------------------------------------------------------

    /**
     * @notice Override decimals to 6 for XOF DvP precision.
     *         XOF has no fractional currency unit but 6 decimals allow
     *         micro-unit settlement in DvP atomic swaps.
     */
    function decimals() public pure override returns (uint8) {
        return 6;
    }

    // -------------------------------------------------------------------------
    // Mint & Burn (Issuing Bank Only)
    // -------------------------------------------------------------------------

    /**
     * @notice Mint new fXOF tokens to an address.
     *         Represents a tokenized deposit by the issuing bank.
     *         Recipient must be KYC-active.
     * @param to     Recipient address
     * @param amount Amount in micro-XOF (1 XOF = 1_000_000 units)
     */
    function mint(address to, uint256 amount)
        external
        onlyIssuingBank
        platformActive
    {
        require(to != address(0), "SettlementToken: mint to zero address");
        require(amount > 0, "SettlementToken: zero mint amount");
        require(kycRegistry.isActive(to), "SettlementToken: recipient not KYC-active");
        require(!_frozen[to], "SettlementToken: recipient account is frozen");

        _mint(to, amount);
        emit Mint(to, amount, msg.sender);
    }

    /**
     * @notice Burn fXOF tokens from an address (redemption / withdrawal).
     *         Represents the issuing bank destroying tokenized deposits upon cash withdrawal.
     * @param from   Address to burn from
     * @param amount Amount in micro-XOF
     */
    function burn(address from, uint256 amount)
        external
        onlyIssuingBank
        platformActive
    {
        require(from != address(0), "SettlementToken: burn from zero address");
        require(amount > 0, "SettlementToken: zero burn amount");
        require(!_frozen[from], "SettlementToken: account is frozen");

        _burn(from, amount);
        emit Burn(from, amount, msg.sender);
    }

    // -------------------------------------------------------------------------
    // Freeze Controls (GovernanceController Only)
    // -------------------------------------------------------------------------

    /**
     * @notice Freeze an account. Frozen accounts cannot send or receive tokens.
     *         Used for regulatory seizure, court orders, FATF compliance.
     */
    function freeze(address account) external onlyGovernance {
        require(account != address(0), "SettlementToken: zero address");
        require(!_frozen[account], "SettlementToken: account already frozen");
        _frozen[account] = true;
        emit AccountFrozen(account, msg.sender);
    }

    /**
     * @notice Unfreeze a previously frozen account.
     */
    function unfreeze(address account) external onlyGovernance {
        require(account != address(0), "SettlementToken: zero address");
        require(_frozen[account], "SettlementToken: account not frozen");
        _frozen[account] = false;
        emit AccountUnfrozen(account, msg.sender);
    }

    // -------------------------------------------------------------------------
    // Force Transfer (GovernanceController Only  -  regulatory seizure)
    // -------------------------------------------------------------------------

    /**
     * @notice Execute a regulatory force transfer (seizure).
     *         Called by GovernanceController after 2-of-3 multi-sig approval.
     *         Bypasses KYC and frozen checks to allow transfer of seized assets.
     */
    function governanceForceTransfer(address from, address to, uint256 amount)
        external
        onlyGovernance
    {
        require(from != address(0) && to != address(0), "SettlementToken: zero address");
        require(amount > 0, "SettlementToken: zero amount");
        _governanceTransferActive = true;
        _transfer(from, to, amount);
        _governanceTransferActive = false;
        emit ForceTransferExecuted(from, to, amount);
    }

    // -------------------------------------------------------------------------
    // Issuing Bank Management
    // -------------------------------------------------------------------------

    /**
     * @notice Update the issuing bank address (GovernanceController only)
     */
    function updateIssuingBank(address newBank) external onlyGovernance {
        require(newBank != address(0), "SettlementToken: zero address");
        address old = issuingBank;
        issuingBank = newBank;
        emit IssuingBankUpdated(old, newBank);
    }

    // -------------------------------------------------------------------------
    // View Functions
    // -------------------------------------------------------------------------

    function isFrozen(address account) external view returns (bool) {
        return _frozen[account];
    }

    // -------------------------------------------------------------------------
    // Internal Transfer Hook  -  KYC and Freeze Gate
    // -------------------------------------------------------------------------

    /**
     * @notice Override ERC-20 _update to enforce KYC and freeze checks on every transfer.
     *         Mint (from == address(0)) and burn (to == address(0)) bypass some checks
     *         as they are already restricted to the issuing bank.
     */
    function _update(address from, address to, uint256 amount)
        internal
        override
    {
        // Governance force-transfers bypass all checks by design.
        if (!_governanceTransferActive) {
            // Platform-level guard on all updates
            if (!governance.isKillSwitchActive() && !governance.isPaused(address(this))) {
                // Transfer (not mint or burn)
                if (from != address(0) && to != address(0)) {
                    require(!_frozen[from], "SettlementToken: sender account is frozen");
                    require(!_frozen[to], "SettlementToken: recipient account is frozen");
                    require(kycRegistry.isActive(from), "SettlementToken: sender not KYC-active");
                    require(kycRegistry.isActive(to), "SettlementToken: recipient not KYC-active");
                }
            }
        }
        super._update(from, to, amount);
    }
}

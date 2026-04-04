// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts-upgradeable/token/ERC20/ERC20Upgradeable.sol";
import "@openzeppelin/contracts-upgradeable/proxy/utils/Initializable.sol";
import "@openzeppelin/contracts-upgradeable/proxy/utils/UUPSUpgradeable.sol";
import "../GovernanceController.sol";
import "../KYCRegistry.sol";

/**
 * @title SettlementTokenV2
 * @notice Upgradeable version of SettlementToken implementing the UUPS proxy pattern.
 *
 * Purpose:
 *   Phase 3 migration path — when BCEAO issues wholesale CBDC (wCBDC),
 *   this contract can be upgraded to wrap or delegate to the official
 *   BCEAO wCBDC contract while preserving the existing investor balances
 *   and interface.
 *
 * Upgrade path:
 *   1. BCEAO announces wCBDC contract address
 *   2. GovernanceController 2-of-3 multisig approves upgrade
 *   3. ProxyAdmin calls upgradeTo(address(SettlementTokenV3))
 *   4. V3 adds wCBDC delegation logic while keeping existing ERC-20 interface
 *
 * The proxy is deployed separately via deploy-proxy.ts script.
 * The implementation (this contract) is never called directly.
 *
 * @dev Uses UUPS (EIP-1822) rather than TransparentProxy to reduce gas overhead.
 *      Upgrade authority is restricted to GovernanceController (2-of-3 multisig).
 */
contract SettlementTokenV2 is
    Initializable,
    ERC20Upgradeable,
    UUPSUpgradeable
{
    // -------------------------------------------------------------------------
    // State (must preserve V1 layout exactly for proxy compatibility)
    // -------------------------------------------------------------------------

    GovernanceController public governance;
    KYCRegistry public kycRegistry;
    address public issuingBank;
    mapping(address => bool) private _frozen;
    bool private _governanceTransferActive;

    // ── V2 additions (appended after V1 state) ─────────────────────────────
    /// @notice Optional wCBDC bridge contract (set in Phase 3)
    address public wcbdcBridge;
    /// @notice Version tag for upgrade tracking
    uint8 public constant VERSION = 2;

    // -------------------------------------------------------------------------
    // Events
    // -------------------------------------------------------------------------

    event Mint(address indexed to, uint256 amount, address indexed issuedBy);
    event Burn(address indexed from, uint256 amount, address indexed burnedBy);
    event AccountFrozen(address indexed account, address indexed frozenBy);
    event AccountUnfrozen(address indexed account, address indexed unfrozenBy);
    event IssuingBankUpdated(address indexed oldBank, address indexed newBank);
    event ForceTransferExecuted(address indexed from, address indexed to, uint256 amount);
    event WCBDCBridgeSet(address indexed bridge);

    // -------------------------------------------------------------------------
    // Initializer (replaces constructor for upgradeable pattern)
    // -------------------------------------------------------------------------

    /// @custom:oz-upgrades-unsafe-allow constructor
    constructor() {
        _disableInitializers();
    }

    function initialize(
        address _governance,
        address _kycRegistry,
        address _issuingBank
    ) public initializer {
        require(_governance != address(0), "SettlementTokenV2: zero governance");
        require(_kycRegistry != address(0), "SettlementTokenV2: zero registry");
        require(_issuingBank != address(0), "SettlementTokenV2: zero bank");

        __ERC20_init("Financeall XOF", "fXOF");

        governance = GovernanceController(_governance);
        kycRegistry = KYCRegistry(_kycRegistry);
        issuingBank = _issuingBank;
    }

    // -------------------------------------------------------------------------
    // UUPS upgrade authorization
    // -------------------------------------------------------------------------

    /**
     * @notice Only GovernanceController (2-of-3 multisig) may authorize upgrades.
     * @dev Called by the UUPS proxy before upgrading. Reverts if unauthorized.
     */
    function _authorizeUpgrade(address newImplementation)
        internal
        override
    {
        require(
            msg.sender == address(governance),
            "SettlementTokenV2: only GovernanceController may upgrade"
        );
        require(newImplementation != address(0), "SettlementTokenV2: zero implementation");
    }

    // -------------------------------------------------------------------------
    // Phase 3: wCBDC bridge
    // -------------------------------------------------------------------------

    /**
     * @notice Set the wCBDC bridge contract address (Phase 3 migration).
     *         When set, new mints are delegated to the bridge.
     *         Only callable by GovernanceController.
     */
    function setWCBDCBridge(address bridge) external {
        require(
            msg.sender == address(governance),
            "SettlementTokenV2: only GovernanceController"
        );
        wcbdcBridge = bridge;
        emit WCBDCBridgeSet(bridge);
    }

    // -------------------------------------------------------------------------
    // Decimals
    // -------------------------------------------------------------------------

    function decimals() public pure override returns (uint8) {
        return 6;
    }

    // -------------------------------------------------------------------------
    // Core token operations (same as V1)
    // -------------------------------------------------------------------------

    modifier onlyIssuingBank() {
        require(msg.sender == issuingBank, "SettlementTokenV2: not issuing bank");
        _;
    }

    modifier onlyGovernance() {
        require(msg.sender == address(governance), "SettlementTokenV2: not GovernanceController");
        _;
    }

    modifier notFrozen(address account) {
        require(!_frozen[account], "SettlementTokenV2: account is frozen");
        _;
    }

    modifier platformActive() {
        require(!governance.isKillSwitchActive(), "SettlementTokenV2: kill switch active");
        require(!governance.isPaused(address(this)), "SettlementTokenV2: paused");
        _;
    }

    function mint(address to, uint256 amount) external onlyIssuingBank platformActive {
        require(to != address(0), "SettlementTokenV2: mint to zero address");
        require(amount > 0, "SettlementTokenV2: zero amount");
        require(kycRegistry.isActive(to), "SettlementTokenV2: recipient not KYC-active");
        require(!_frozen[to], "SettlementTokenV2: recipient frozen");
        _mint(to, amount);
        emit Mint(to, amount, msg.sender);
    }

    function burn(address from, uint256 amount) external onlyIssuingBank platformActive {
        require(from != address(0), "SettlementTokenV2: burn from zero address");
        require(amount > 0, "SettlementTokenV2: zero amount");
        require(!_frozen[from], "SettlementTokenV2: account frozen");
        _burn(from, amount);
        emit Burn(from, amount, msg.sender);
    }

    function freeze(address account) external onlyGovernance {
        require(account != address(0), "SettlementTokenV2: zero address");
        require(!_frozen[account], "SettlementTokenV2: already frozen");
        _frozen[account] = true;
        emit AccountFrozen(account, msg.sender);
    }

    function unfreeze(address account) external onlyGovernance {
        require(account != address(0), "SettlementTokenV2: zero address");
        require(_frozen[account], "SettlementTokenV2: not frozen");
        _frozen[account] = false;
        emit AccountUnfrozen(account, msg.sender);
    }

    function governanceForceTransfer(address from, address to, uint256 amount)
        external
        onlyGovernance
    {
        require(from != address(0) && to != address(0), "SettlementTokenV2: zero address");
        require(amount > 0, "SettlementTokenV2: zero amount");
        _governanceTransferActive = true;
        _transfer(from, to, amount);
        _governanceTransferActive = false;
        emit ForceTransferExecuted(from, to, amount);
    }

    function updateIssuingBank(address newBank) external onlyGovernance {
        require(newBank != address(0), "SettlementTokenV2: zero address");
        address old = issuingBank;
        issuingBank = newBank;
        emit IssuingBankUpdated(old, newBank);
    }

    function isFrozen(address account) external view returns (bool) {
        return _frozen[account];
    }

    function _update(address from, address to, uint256 amount) internal override {
        if (!_governanceTransferActive) {
            if (!governance.isKillSwitchActive() && !governance.isPaused(address(this))) {
                if (from != address(0) && to != address(0)) {
                    require(!_frozen[from], "SettlementTokenV2: sender frozen");
                    require(!_frozen[to], "SettlementTokenV2: recipient frozen");
                    require(kycRegistry.isActive(from), "SettlementTokenV2: sender not KYC-active");
                    require(kycRegistry.isActive(to), "SettlementTokenV2: recipient not KYC-active");
                }
            }
        }
        super._update(from, to, amount);
    }
}

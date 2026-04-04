// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./GovernanceController.sol";

/**
 * @title KYCRegistry
 * @notice Identity verification registry for the Benin Tokenized Finance Platform.
 *         Stores hashed identity status only  -  no PII is stored on-chain.
 *         Supports the dual-pathway KYC model:
 *           - RAVIP (Registre des Actes de l'état civil et de la Population Intégrée) for nationals
 *           - Consular verification for diaspora investors
 *
 * @dev Write access is restricted to Commission Bancaire address.
 *      GovernanceController can override any status (emergency / court order).
 *      Status transitions are strictly validated to prevent invalid downgrade paths.
 */
contract KYCRegistry {
    // -------------------------------------------------------------------------
    // Enumerations
    // -------------------------------------------------------------------------

    /**
     * @notice KYC lifecycle status for an investor address
     *
     * NONE               -  Address not registered
     * PENDING_RAVIP      -  Awaiting RAVIP national ID verification
     * PENDING_CONSULAR   -  Awaiting consular/diaspora verification
     * ACTIVE             -  Fully verified; may participate in all markets
     * SUSPENDED          -  Temporarily blocked (investigation, AML alert)
     * BLACKLISTED        -  Permanently barred (court order, FATF list)
     */
    enum KYCStatus {
        NONE,
        PENDING_RAVIP,
        PENDING_CONSULAR,
        ACTIVE,
        SUSPENDED,
        BLACKLISTED
    }

    // -------------------------------------------------------------------------
    // State Variables
    // -------------------------------------------------------------------------

    GovernanceController public immutable governance;

    /// @notice investor address => KYC status
    mapping(address => KYCStatus) private _status;

    /// @notice investor address => AML flag hash (0 means no flag)
    ///         The hash encodes: flag type, timestamp, reporting authority  -  computed off-chain
    mapping(address => bytes32) private _amlFlag;

    /// @notice investor address => unix timestamp of last status change
    mapping(address => uint256) public lastStatusUpdate;

    // -------------------------------------------------------------------------
    // Events
    // -------------------------------------------------------------------------

    event KYCStatusSet(address indexed investor, KYCStatus indexed oldStatus, KYCStatus indexed newStatus, address setBy);
    event AMLFlagAdded(address indexed investor, bytes32 flagHash, address flaggedBy);
    event AMLFlagRemoved(address indexed investor, address removedBy);
    event RegistryOverride(address indexed investor, KYCStatus newStatus, address indexed by);

    // -------------------------------------------------------------------------
    // Modifiers
    // -------------------------------------------------------------------------

    modifier onlyCommBancaire() {
        require(
            msg.sender == governance.commBancaire(),
            "KYCRegistry: caller is not Commission Bancaire"
        );
        _;
    }

    modifier onlyCommBancaireOrGovernance() {
        require(
            msg.sender == governance.commBancaire() || msg.sender == address(governance),
            "KYCRegistry: caller is not authorised"
        );
        _;
    }

    modifier platformActive() {
        require(!governance.isKillSwitchActive(), "KYCRegistry: platform kill switch active");
        require(!governance.isPaused(address(this)), "KYCRegistry: registry is paused");
        _;
    }

    // -------------------------------------------------------------------------
    // Constructor
    // -------------------------------------------------------------------------

    constructor(address _governance) {
        require(_governance != address(0), "KYCRegistry: zero governance address");
        governance = GovernanceController(_governance);
    }

    // -------------------------------------------------------------------------
    // Write Functions  -  Commission Bancaire restricted
    // -------------------------------------------------------------------------

    /**
     * @notice Set or update the KYC status of an investor.
     *         Enforces valid transition rules to prevent illegal downgrades.
     * @param investor  Wallet address of the investor
     * @param newStatus New KYC status
     */
    function setStatus(address investor, KYCStatus newStatus)
        external
        onlyCommBancaire
        platformActive
    {
        require(investor != address(0), "KYCRegistry: zero investor address");
        KYCStatus oldStatus = _status[investor];
        _validateTransition(oldStatus, newStatus);

        _status[investor] = newStatus;
        lastStatusUpdate[investor] = block.timestamp;
        emit KYCStatusSet(investor, oldStatus, newStatus, msg.sender);
    }

    /**
     * @notice Record an AML flag against an investor.
     *         The flag hash is computed off-chain and includes: flag type,
     *         reporting authority, timestamp, and case reference.
     *         Adding a flag automatically suspends the investor.
     * @param investor  Investor wallet address
     * @param flagHash  keccak256 hash of AML flag data (no PII on-chain)
     */
    function addAMLFlag(address investor, bytes32 flagHash)
        external
        onlyCommBancaire
        platformActive
    {
        require(investor != address(0), "KYCRegistry: zero investor address");
        require(flagHash != bytes32(0), "KYCRegistry: empty flag hash");

        _amlFlag[investor] = flagHash;

        // Automatically suspend the investor when flagged
        KYCStatus oldStatus = _status[investor];
        if (oldStatus != KYCStatus.SUSPENDED && oldStatus != KYCStatus.BLACKLISTED) {
            _status[investor] = KYCStatus.SUSPENDED;
            lastStatusUpdate[investor] = block.timestamp;
            emit KYCStatusSet(investor, oldStatus, KYCStatus.SUSPENDED, msg.sender);
        }

        emit AMLFlagAdded(investor, flagHash, msg.sender);
    }

    /**
     * @notice Remove an AML flag (e.g. after investigation clears the investor).
     *         Does NOT automatically restore ACTIVE status  -  must be done separately.
     */
    function removeAMLFlag(address investor)
        external
        onlyCommBancaire
        platformActive
    {
        require(investor != address(0), "KYCRegistry: zero investor address");
        require(_amlFlag[investor] != bytes32(0), "KYCRegistry: no AML flag to remove");

        _amlFlag[investor] = bytes32(0);
        emit AMLFlagRemoved(investor, msg.sender);
    }

    // -------------------------------------------------------------------------
    // Governance Override
    // -------------------------------------------------------------------------

    /**
     * @notice GovernanceController can override any investor status directly.
     *         Used for emergency freeze (court orders, FATF mandates).
     *         Bypasses normal transition validation.
     */
    function governanceSetStatus(address investor, KYCStatus newStatus)
        external
    {
        require(
            msg.sender == address(governance),
            "KYCRegistry: only GovernanceController"
        );
        require(investor != address(0), "KYCRegistry: zero investor address");

        KYCStatus oldStatus = _status[investor];
        _status[investor] = newStatus;
        lastStatusUpdate[investor] = block.timestamp;

        emit KYCStatusSet(investor, oldStatus, newStatus, msg.sender);
        emit RegistryOverride(investor, newStatus, msg.sender);
    }

    // -------------------------------------------------------------------------
    // Read Functions
    // -------------------------------------------------------------------------

    /**
     * @notice Get the KYC status of an investor
     */
    function getStatus(address investor) external view returns (KYCStatus) {
        return _status[investor];
    }

    /**
     * @notice Returns true if the investor is ACTIVE and has no AML flag
     * @dev Called by SettlementToken, BondToken, PropertySPV, and MarketPlace
     *      on every transfer to enforce KYC gate.
     */
    function isActive(address investor) external view returns (bool) {
        return _status[investor] == KYCStatus.ACTIVE && _amlFlag[investor] == bytes32(0);
    }

    /**
     * @notice Get the AML flag hash for an investor (0 means no flag)
     */
    function getAMLFlag(address investor) external view returns (bytes32) {
        return _amlFlag[investor];
    }

    /**
     * @notice Check if an investor has any AML flag
     */
    function hasAMLFlag(address investor) external view returns (bool) {
        return _amlFlag[investor] != bytes32(0);
    }

    // -------------------------------------------------------------------------
    // Internal Helpers
    // -------------------------------------------------------------------------

    /**
     * @notice Enforce valid KYC status transition rules.
     *         Prevents Commission Bancaire from making arbitrary illegal jumps.
     *
     * Allowed transitions:
     *   NONE           → PENDING_RAVIP, PENDING_CONSULAR
     *   PENDING_RAVIP  → ACTIVE, SUSPENDED, BLACKLISTED
     *   PENDING_CONSULAR → ACTIVE, SUSPENDED, BLACKLISTED
     *   ACTIVE         → SUSPENDED, BLACKLISTED
     *   SUSPENDED      → ACTIVE, BLACKLISTED, PENDING_RAVIP, PENDING_CONSULAR
     *   BLACKLISTED    → (no transitions  -  permanent, only governance override)
     */
    function _validateTransition(KYCStatus from, KYCStatus to) internal pure {
        if (from == KYCStatus.NONE) {
            require(
                to == KYCStatus.PENDING_RAVIP || to == KYCStatus.PENDING_CONSULAR,
                "KYCRegistry: invalid transition from NONE"
            );
        } else if (from == KYCStatus.PENDING_RAVIP || from == KYCStatus.PENDING_CONSULAR) {
            require(
                to == KYCStatus.ACTIVE || to == KYCStatus.SUSPENDED || to == KYCStatus.BLACKLISTED,
                "KYCRegistry: invalid transition from PENDING"
            );
        } else if (from == KYCStatus.ACTIVE) {
            require(
                to == KYCStatus.SUSPENDED || to == KYCStatus.BLACKLISTED,
                "KYCRegistry: invalid transition from ACTIVE"
            );
        } else if (from == KYCStatus.SUSPENDED) {
            require(
                to == KYCStatus.ACTIVE || to == KYCStatus.BLACKLISTED ||
                to == KYCStatus.PENDING_RAVIP || to == KYCStatus.PENDING_CONSULAR,
                "KYCRegistry: invalid transition from SUSPENDED"
            );
        } else if (from == KYCStatus.BLACKLISTED) {
            revert("KYCRegistry: BLACKLISTED status is permanent  -  use governance override");
        }
    }
}

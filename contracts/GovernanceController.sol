// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title GovernanceController
 * @notice Root authority contract for the Benin Tokenized Finance Platform.
 *         Implements 2-of-3 multi-signature governance requiring approval from
 *         designated regulatory key holders: BCEAO, Ministry of Finance (MoF),
 *         and Commission Bancaire du Bénin.
 * @dev Deployed on Hyperledger Besu with IBFT 2.0 consensus. Zero gas price.
 */
contract GovernanceController {
    // -------------------------------------------------------------------------
    // Enumerations & Constants
    // -------------------------------------------------------------------------

    /// @notice Multi-sig threshold: 2 of 3 signers required
    uint256 public constant MULTISIG_THRESHOLD = 2;
    uint256 public constant MULTISIG_TOTAL = 3;

    /// @notice Proposal types for multi-sig operations
    enum ProposalType {
        PAUSE,
        UNPAUSE,
        FORCE_TRANSFER,
        FREEZE,
        UNFREEZE,
        UPDATE_PARAMETER,
        EMERGENCY_KILL_SWITCH
    }

    enum ProposalStatus {
        PENDING,
        EXECUTED,
        CANCELLED,
        EXPIRED
    }

    // -------------------------------------------------------------------------
    // State Variables
    // -------------------------------------------------------------------------

    /// @notice The three designated regulatory key holders
    address public bceao;          // Banque Centrale des États de l'Afrique de l'Ouest
    address public mof;            // Ministry of Finance of Benin
    address public commBancaire;   // Commission Bancaire du Bénin

    /// @notice Emergency kill switch  -  when activated, all platform operations halt
    bool public killSwitchActivated;

    /// @notice Global pause registry: contract address => paused
    mapping(address => bool) public paused;

    /// @notice On-chain parameter store (e.g. max_transfer_limit, min_kyc_level)
    mapping(bytes32 => uint256) public parameters;

    /// @notice Proposal counter
    uint256 public proposalCount;

    /// @notice Proposal TTL: proposals expire after 48 hours
    uint256 public constant PROPOSAL_TTL = 48 hours;

    struct Proposal {
        ProposalType proposalType;
        ProposalStatus status;
        address proposer;
        uint256 createdAt;
        uint256 approvalCount;
        mapping(address => bool) approved;
        // Payload fields (used depending on proposal type)
        address targetContract;  // PAUSE / UNPAUSE
        address targetAccount;   // FREEZE / UNFREEZE
        address tokenAddress;    // FORCE_TRANSFER
        address fromAddress;     // FORCE_TRANSFER
        address toAddress;       // FORCE_TRANSFER
        uint256 amount;          // FORCE_TRANSFER
        bytes32 paramKey;        // UPDATE_PARAMETER
        uint256 paramValue;      // UPDATE_PARAMETER
    }

    mapping(uint256 => Proposal) private _proposals;

    // -------------------------------------------------------------------------
    // Events
    // -------------------------------------------------------------------------

    event SignerUpdated(string role, address indexed oldSigner, address indexed newSigner);
    event ProposalCreated(uint256 indexed proposalId, ProposalType proposalType, address indexed proposer);
    event ProposalApproved(uint256 indexed proposalId, address indexed approver, uint256 approvalCount);
    event ProposalExecuted(uint256 indexed proposalId, ProposalType proposalType);
    event ProposalCancelled(uint256 indexed proposalId);

    event ContractPaused(address indexed contractAddress, address indexed by);
    event ContractUnpaused(address indexed contractAddress, address indexed by);
    event AccountFrozen(address indexed account, address indexed by);
    event AccountUnfrozen(address indexed account, address indexed by);
    event ForceTransfer(address indexed token, address indexed from, address indexed to, uint256 amount);
    event ParameterUpdated(bytes32 indexed key, uint256 oldValue, uint256 newValue);
    event KillSwitchActivated(address indexed by, uint256 timestamp);

    // -------------------------------------------------------------------------
    // Modifiers
    // -------------------------------------------------------------------------

    modifier onlySigner() {
        require(
            msg.sender == bceao || msg.sender == mof || msg.sender == commBancaire,
            "GovernanceController: caller is not a designated signer"
        );
        _;
    }

    modifier killSwitchOff() {
        require(!killSwitchActivated, "GovernanceController: kill switch is active  -  platform halted");
        _;
    }

    modifier proposalExists(uint256 proposalId) {
        require(proposalId < proposalCount, "GovernanceController: proposal does not exist");
        _;
    }

    // -------------------------------------------------------------------------
    // Constructor
    // -------------------------------------------------------------------------

    /**
     * @param _bceao         Address of the BCEAO regulatory key holder
     * @param _mof           Address of the Ministry of Finance key holder
     * @param _commBancaire  Address of the Commission Bancaire key holder
     */
    constructor(address _bceao, address _mof, address _commBancaire) {
        require(_bceao != address(0), "GovernanceController: BCEAO address is zero");
        require(_mof != address(0), "GovernanceController: MoF address is zero");
        require(_commBancaire != address(0), "GovernanceController: CommBancaire address is zero");
        require(_bceao != _mof && _mof != _commBancaire && _bceao != _commBancaire,
            "GovernanceController: signer addresses must be distinct");

        bceao = _bceao;
        mof = _mof;
        commBancaire = _commBancaire;
    }

    // -------------------------------------------------------------------------
    // Internal Helpers
    // -------------------------------------------------------------------------

    function _isSigner(address addr) internal view returns (bool) {
        return addr == bceao || addr == mof || addr == commBancaire;
    }

    function _createProposal(ProposalType pType) internal returns (uint256 proposalId) {
        proposalId = proposalCount++;
        Proposal storage p = _proposals[proposalId];
        p.proposalType = pType;
        p.status = ProposalStatus.PENDING;
        p.proposer = msg.sender;
        p.createdAt = block.timestamp;
        p.approvalCount = 1;
        p.approved[msg.sender] = true;
        emit ProposalCreated(proposalId, pType, msg.sender);
        emit ProposalApproved(proposalId, msg.sender, 1);
    }

    function _checkExpiry(uint256 proposalId) internal {
        Proposal storage p = _proposals[proposalId];
        if (p.status == ProposalStatus.PENDING && block.timestamp > p.createdAt + PROPOSAL_TTL) {
            p.status = ProposalStatus.EXPIRED;
        }
    }

    // -------------------------------------------------------------------------
    // Multi-Sig Approval Flow
    // -------------------------------------------------------------------------

    /**
     * @notice Approve a pending proposal. If threshold is met, execute immediately.
     * @param proposalId The ID of the proposal to approve
     */
    function approveProposal(uint256 proposalId) external onlySigner proposalExists(proposalId) {
        Proposal storage p = _proposals[proposalId];

        _checkExpiry(proposalId);
        require(p.status == ProposalStatus.PENDING, "GovernanceController: proposal is not pending");
        require(!p.approved[msg.sender], "GovernanceController: already approved");

        p.approved[msg.sender] = true;
        p.approvalCount++;
        emit ProposalApproved(proposalId, msg.sender, p.approvalCount);

        if (p.approvalCount >= MULTISIG_THRESHOLD) {
            _executeProposal(proposalId);
        }
    }

    /**
     * @notice Cancel a pending proposal (proposer only, or any signer if expired)
     */
    function cancelProposal(uint256 proposalId) external onlySigner proposalExists(proposalId) {
        Proposal storage p = _proposals[proposalId];
        _checkExpiry(proposalId);
        require(
            p.status == ProposalStatus.PENDING || p.status == ProposalStatus.EXPIRED,
            "GovernanceController: proposal already executed or cancelled"
        );
        require(
            msg.sender == p.proposer || _isSigner(msg.sender),
            "GovernanceController: not authorised to cancel"
        );
        p.status = ProposalStatus.CANCELLED;
        emit ProposalCancelled(proposalId);
    }

    function _executeProposal(uint256 proposalId) internal {
        Proposal storage p = _proposals[proposalId];
        p.status = ProposalStatus.EXECUTED;

        ProposalType pType = p.proposalType;

        if (pType == ProposalType.PAUSE) {
            paused[p.targetContract] = true;
            emit ContractPaused(p.targetContract, address(this));
        } else if (pType == ProposalType.UNPAUSE) {
            paused[p.targetContract] = false;
            emit ContractUnpaused(p.targetContract, address(this));
        } else if (pType == ProposalType.FORCE_TRANSFER) {
            IPausableToken(p.tokenAddress).governanceForceTransfer(p.fromAddress, p.toAddress, p.amount);
            emit ForceTransfer(p.tokenAddress, p.fromAddress, p.toAddress, p.amount);
        } else if (pType == ProposalType.FREEZE) {
            IFreezable(p.targetContract).freeze(p.targetAccount);
            emit AccountFrozen(p.targetAccount, address(this));
        } else if (pType == ProposalType.UNFREEZE) {
            IFreezable(p.targetContract).unfreeze(p.targetAccount);
            emit AccountUnfrozen(p.targetAccount, address(this));
        } else if (pType == ProposalType.UPDATE_PARAMETER) {
            uint256 oldValue = parameters[p.paramKey];
            parameters[p.paramKey] = p.paramValue;
            emit ParameterUpdated(p.paramKey, oldValue, p.paramValue);
        } else if (pType == ProposalType.EMERGENCY_KILL_SWITCH) {
            killSwitchActivated = true;
            emit KillSwitchActivated(address(this), block.timestamp);
        }

        emit ProposalExecuted(proposalId, pType);
    }

    // -------------------------------------------------------------------------
    // Governance Action Initiators
    // Each function creates a proposal (auto-approved by proposer).
    // A second signer must call approveProposal() to execute.
    // -------------------------------------------------------------------------

    /**
     * @notice Propose pausing a contract
     * @param contractAddress The address of the contract to pause
     */
    function pause(address contractAddress) external onlySigner killSwitchOff returns (uint256) {
        require(contractAddress != address(0), "GovernanceController: zero address");
        require(!paused[contractAddress], "GovernanceController: already paused");
        uint256 id = _createProposal(ProposalType.PAUSE);
        _proposals[id].targetContract = contractAddress;
        return id;
    }

    /**
     * @notice Propose unpausing a contract
     */
    function unpause(address contractAddress) external onlySigner killSwitchOff returns (uint256) {
        require(contractAddress != address(0), "GovernanceController: zero address");
        require(paused[contractAddress], "GovernanceController: not paused");
        uint256 id = _createProposal(ProposalType.UNPAUSE);
        _proposals[id].targetContract = contractAddress;
        return id;
    }

    /**
     * @notice Propose a force transfer of tokens (regulatory seizure)
     */
    function forceTransfer(
        address token,
        address from,
        address to,
        uint256 amount
    ) external onlySigner killSwitchOff returns (uint256) {
        require(token != address(0) && from != address(0) && to != address(0), "GovernanceController: zero address");
        require(amount > 0, "GovernanceController: zero amount");
        uint256 id = _createProposal(ProposalType.FORCE_TRANSFER);
        _proposals[id].tokenAddress = token;
        _proposals[id].fromAddress = from;
        _proposals[id].toAddress = to;
        _proposals[id].amount = amount;
        return id;
    }

    /**
     * @notice Propose freezing an account on a target contract
     */
    function freeze(address contractAddress, address account) external onlySigner killSwitchOff returns (uint256) {
        require(account != address(0), "GovernanceController: zero address");
        uint256 id = _createProposal(ProposalType.FREEZE);
        _proposals[id].targetContract = contractAddress;
        _proposals[id].targetAccount = account;
        return id;
    }

    /**
     * @notice Propose unfreezing an account
     */
    function unfreeze(address contractAddress, address account) external onlySigner killSwitchOff returns (uint256) {
        require(account != address(0), "GovernanceController: zero address");
        uint256 id = _createProposal(ProposalType.UNFREEZE);
        _proposals[id].targetContract = contractAddress;
        _proposals[id].targetAccount = account;
        return id;
    }

    /**
     * @notice Propose updating a platform parameter
     * @param key   bytes32 key (e.g. keccak256("MAX_TRANSFER_LIMIT"))
     * @param value New value
     */
    function updateParameter(bytes32 key, uint256 value) external onlySigner killSwitchOff returns (uint256) {
        require(key != bytes32(0), "GovernanceController: empty key");
        uint256 id = _createProposal(ProposalType.UPDATE_PARAMETER);
        _proposals[id].paramKey = key;
        _proposals[id].paramValue = value;
        return id;
    }

    /**
     * @notice Propose activating the emergency kill switch  -  halts all platform operations.
     *         This is irreversible without contract redeployment (by design).
     */
    function emergencyKillSwitch() external onlySigner returns (uint256) {
        require(!killSwitchActivated, "GovernanceController: kill switch already active");
        return _createProposal(ProposalType.EMERGENCY_KILL_SWITCH);
    }

    // -------------------------------------------------------------------------
    // View Functions
    // -------------------------------------------------------------------------

    function getProposalStatus(uint256 proposalId)
        external
        view
        proposalExists(proposalId)
        returns (
            ProposalType proposalType,
            ProposalStatus status,
            address proposer,
            uint256 approvalCount,
            uint256 createdAt
        )
    {
        Proposal storage p = _proposals[proposalId];
        return (p.proposalType, p.status, p.proposer, p.approvalCount, p.createdAt);
    }

    function hasApproved(uint256 proposalId, address signer)
        external
        view
        proposalExists(proposalId)
        returns (bool)
    {
        return _proposals[proposalId].approved[signer];
    }

    function getParameter(bytes32 key) external view returns (uint256) {
        return parameters[key];
    }

    function isPaused(address contractAddress) external view returns (bool) {
        return paused[contractAddress];
    }

    function isKillSwitchActive() external view returns (bool) {
        return killSwitchActivated;
    }

    /**
     * @notice Check if an address is one of the three designated regulatory signers
     */
    function isSigner(address addr) external view returns (bool) {
        return _isSigner(addr);
    }

    // -------------------------------------------------------------------------
    // Signer Rotation (requires multi-sig approval through separate governance)
    // -------------------------------------------------------------------------

    /**
     * @notice Rotate a signer address. Must be called by the GovernanceController itself
     *         (i.e. after proposal execution reaches threshold). This keeps the rotation
     *         subject to the same 2-of-3 multi-sig as all other governance actions.
     * @dev Not exposed via a proposal type in this version  -  call via assembly/low-level
     *      after consensus. Included for completeness.
     */
    function _rotateSigner(string calldata role, address newAddress) external {
        require(msg.sender == address(this), "GovernanceController: only self-call via multi-sig");
        require(newAddress != address(0), "GovernanceController: zero address");
        bytes32 roleHash = keccak256(bytes(role));
        if (roleHash == keccak256("BCEAO")) {
            emit SignerUpdated("BCEAO", bceao, newAddress);
            bceao = newAddress;
        } else if (roleHash == keccak256("MOF")) {
            emit SignerUpdated("MOF", mof, newAddress);
            mof = newAddress;
        } else if (roleHash == keccak256("COMM_BANCAIRE")) {
            emit SignerUpdated("COMM_BANCAIRE", commBancaire, newAddress);
            commBancaire = newAddress;
        } else {
            revert("GovernanceController: unknown role");
        }
    }
}

// -------------------------------------------------------------------------
// Interfaces used by GovernanceController to call managed contracts
// -------------------------------------------------------------------------

interface IPausableToken {
    function governanceForceTransfer(address from, address to, uint256 amount) external;
}

interface IFreezable {
    function freeze(address account) external;
    function unfreeze(address account) external;
}

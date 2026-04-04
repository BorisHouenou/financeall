import { expect } from "chai";
import { ethers } from "hardhat";
import { SignerWithAddress } from "@nomicfoundation/hardhat-ethers/signers";
import { GovernanceController } from "../typechain-types";

describe("GovernanceController", function () {
  let governance: GovernanceController;
  let bceao: SignerWithAddress;
  let mof: SignerWithAddress;
  let commBancaire: SignerWithAddress;
  let stranger: SignerWithAddress;
  let targetContract: SignerWithAddress;
  let targetAccount: SignerWithAddress;

  beforeEach(async function () {
    [, bceao, mof, commBancaire, stranger, targetContract, targetAccount] =
      await ethers.getSigners();

    const GovernanceFactory = await ethers.getContractFactory("GovernanceController");
    governance = await GovernanceFactory.deploy(
      bceao.address,
      mof.address,
      commBancaire.address
    );
    await governance.waitForDeployment();
  });

  // ---------------------------------------------------------------------------
  // Deployment
  // ---------------------------------------------------------------------------
  describe("Deployment", function () {
    it("sets the three regulatory signers correctly", async function () {
      expect(await governance.bceao()).to.equal(bceao.address);
      expect(await governance.mof()).to.equal(mof.address);
      expect(await governance.commBancaire()).to.equal(commBancaire.address);
    });

    it("initializes kill switch as inactive", async function () {
      expect(await governance.isKillSwitchActive()).to.equal(false);
    });

    it("initializes proposalCount at 0", async function () {
      expect(await governance.proposalCount()).to.equal(0n);
    });

    it("rejects duplicate signer addresses", async function () {
      const Factory = await ethers.getContractFactory("GovernanceController");
      await expect(
        Factory.deploy(bceao.address, bceao.address, commBancaire.address)
      ).to.be.revertedWith("GovernanceController: signer addresses must be distinct");
    });

    it("rejects zero signer addresses", async function () {
      const Factory = await ethers.getContractFactory("GovernanceController");
      await expect(
        Factory.deploy(ethers.ZeroAddress, mof.address, commBancaire.address)
      ).to.be.revertedWith("GovernanceController: BCEAO address is zero");
    });
  });

  // ---------------------------------------------------------------------------
  // isSigner
  // ---------------------------------------------------------------------------
  describe("isSigner", function () {
    it("returns true for all three signers", async function () {
      expect(await governance.isSigner(bceao.address)).to.be.true;
      expect(await governance.isSigner(mof.address)).to.be.true;
      expect(await governance.isSigner(commBancaire.address)).to.be.true;
    });

    it("returns false for a non-signer", async function () {
      expect(await governance.isSigner(stranger.address)).to.be.false;
    });
  });

  // ---------------------------------------------------------------------------
  // Multi-sig Pause Flow
  // ---------------------------------------------------------------------------
  describe("Multi-sig pause flow", function () {
    it("creates a PAUSE proposal when BCEAO calls pause()", async function () {
      const tx = await governance.connect(bceao).pause(targetContract.address);
      const receipt = await tx.wait();
      expect(await governance.proposalCount()).to.equal(1n);

      const [pType, status, proposer, approvalCount] =
        await governance.getProposalStatus(0);
      expect(pType).to.equal(0); // ProposalType.PAUSE
      expect(status).to.equal(0); // ProposalStatus.PENDING
      expect(proposer).to.equal(bceao.address);
      expect(approvalCount).to.equal(1n);
    });

    it("emits ProposalCreated and ProposalApproved on pause proposal", async function () {
      await expect(governance.connect(bceao).pause(targetContract.address))
        .to.emit(governance, "ProposalCreated")
        .withArgs(0n, 0, bceao.address)
        .and.to.emit(governance, "ProposalApproved")
        .withArgs(0n, bceao.address, 1n);
    });

    it("executes PAUSE after second signer approves (2-of-3 threshold)", async function () {
      await governance.connect(bceao).pause(targetContract.address);

      await expect(governance.connect(mof).approveProposal(0))
        .to.emit(governance, "ProposalExecuted")
        .withArgs(0n, 0) // ProposalType.PAUSE
        .and.to.emit(governance, "ContractPaused")
        .withArgs(targetContract.address, await governance.getAddress());

      expect(await governance.isPaused(targetContract.address)).to.be.true;

      const [, status, , approvalCount] = await governance.getProposalStatus(0);
      expect(status).to.equal(1); // ProposalStatus.EXECUTED
      expect(approvalCount).to.equal(2n);
    });

    it("does not execute after only 1 approval (below threshold)", async function () {
      await governance.connect(bceao).pause(targetContract.address);
      expect(await governance.isPaused(targetContract.address)).to.be.false;

      const [, status] = await governance.getProposalStatus(0);
      expect(status).to.equal(0); // Still PENDING
    });

    it("prevents double approval by same signer", async function () {
      await governance.connect(bceao).pause(targetContract.address);
      await expect(
        governance.connect(bceao).approveProposal(0)
      ).to.be.revertedWith("GovernanceController: already approved");
    });

    it("non-signer cannot initiate pause", async function () {
      await expect(
        governance.connect(stranger).pause(targetContract.address)
      ).to.be.revertedWith("GovernanceController: caller is not a designated signer");
    });

    it("cannot pause an already-paused contract", async function () {
      await governance.connect(bceao).pause(targetContract.address);
      await governance.connect(mof).approveProposal(0);

      await expect(
        governance.connect(bceao).pause(targetContract.address)
      ).to.be.revertedWith("GovernanceController: already paused");
    });
  });

  // ---------------------------------------------------------------------------
  // Unpause Flow
  // ---------------------------------------------------------------------------
  describe("Multi-sig unpause flow", function () {
    beforeEach(async function () {
      // Pause first
      await governance.connect(bceao).pause(targetContract.address);
      await governance.connect(mof).approveProposal(0);
    });

    it("creates UNPAUSE proposal and executes on second approval", async function () {
      await governance.connect(commBancaire).unpause(targetContract.address);
      await expect(governance.connect(bceao).approveProposal(1))
        .to.emit(governance, "ContractUnpaused")
        .withArgs(targetContract.address, await governance.getAddress());

      expect(await governance.isPaused(targetContract.address)).to.be.false;
    });

    it("cannot unpause a non-paused contract", async function () {
      await expect(
        governance.connect(bceao).unpause(stranger.address)
      ).to.be.revertedWith("GovernanceController: not paused");
    });
  });

  // ---------------------------------------------------------------------------
  // Parameter Update
  // ---------------------------------------------------------------------------
  describe("updateParameter multi-sig", function () {
    const paramKey = ethers.keccak256(ethers.toUtf8Bytes("MAX_TRANSFER_LIMIT"));
    const paramValue = ethers.parseUnits("1000000", 6); // 1M fXOF

    it("proposes and executes parameter update after 2 approvals", async function () {
      await governance.connect(bceao).updateParameter(paramKey, paramValue);
      await expect(governance.connect(commBancaire).approveProposal(0))
        .to.emit(governance, "ParameterUpdated")
        .withArgs(paramKey, 0n, paramValue);

      expect(await governance.getParameter(paramKey)).to.equal(paramValue);
    });

    it("rejects empty parameter key", async function () {
      await expect(
        governance.connect(bceao).updateParameter(ethers.ZeroHash, paramValue)
      ).to.be.revertedWith("GovernanceController: empty key");
    });

    it("parameter remains unchanged until threshold is reached", async function () {
      await governance.connect(bceao).updateParameter(paramKey, paramValue);
      expect(await governance.getParameter(paramKey)).to.equal(0n);
    });
  });

  // ---------------------------------------------------------------------------
  // Emergency Kill Switch
  // ---------------------------------------------------------------------------
  describe("emergencyKillSwitch", function () {
    it("activates kill switch after 2-of-3 approval", async function () {
      await governance.connect(bceao).emergencyKillSwitch();
      expect(await governance.isKillSwitchActive()).to.be.false;

      await expect(governance.connect(mof).approveProposal(0))
        .to.emit(governance, "KillSwitchActivated");

      expect(await governance.isKillSwitchActive()).to.be.true;
    });

    it("blocks new governance actions once kill switch is active", async function () {
      await governance.connect(bceao).emergencyKillSwitch();
      await governance.connect(mof).approveProposal(0);

      await expect(
        governance.connect(bceao).pause(targetContract.address)
      ).to.be.revertedWith("GovernanceController: kill switch is active  -  platform halted");
    });

    it("cannot activate kill switch twice", async function () {
      await governance.connect(bceao).emergencyKillSwitch();
      await governance.connect(mof).approveProposal(0);

      await expect(
        governance.connect(commBancaire).emergencyKillSwitch()
      ).to.be.revertedWith("GovernanceController: kill switch already active");
    });
  });

  // ---------------------------------------------------------------------------
  // Proposal Cancellation
  // ---------------------------------------------------------------------------
  describe("Proposal cancellation", function () {
    it("proposer can cancel their own pending proposal", async function () {
      await governance.connect(bceao).pause(targetContract.address);
      await expect(governance.connect(bceao).cancelProposal(0))
        .to.emit(governance, "ProposalCancelled")
        .withArgs(0n);

      const [, status] = await governance.getProposalStatus(0);
      expect(status).to.equal(2); // CANCELLED
    });

    it("cannot approve a cancelled proposal", async function () {
      await governance.connect(bceao).pause(targetContract.address);
      await governance.connect(bceao).cancelProposal(0);
      await expect(
        governance.connect(mof).approveProposal(0)
      ).to.be.revertedWith("GovernanceController: proposal is not pending");
    });

    it("cannot cancel an executed proposal", async function () {
      await governance.connect(bceao).pause(targetContract.address);
      await governance.connect(mof).approveProposal(0);
      await expect(
        governance.connect(bceao).cancelProposal(0)
      ).to.be.revertedWith("GovernanceController: proposal already executed or cancelled");
    });
  });

  // ---------------------------------------------------------------------------
  // hasApproved
  // ---------------------------------------------------------------------------
  describe("hasApproved", function () {
    it("returns true for the proposer (auto-approved on creation)", async function () {
      await governance.connect(bceao).pause(targetContract.address);
      expect(await governance.hasApproved(0, bceao.address)).to.be.true;
    });

    it("returns false for signers who have not yet approved", async function () {
      await governance.connect(bceao).pause(targetContract.address);
      expect(await governance.hasApproved(0, mof.address)).to.be.false;
    });

    it("reverts for non-existent proposal ID", async function () {
      await expect(governance.hasApproved(999, bceao.address)).to.be.revertedWith(
        "GovernanceController: proposal does not exist"
      );
    });
  });
});

import { expect } from "chai";
import { ethers } from "hardhat";
import { SignerWithAddress } from "@nomicfoundation/hardhat-ethers/signers";
import { GovernanceController, KYCRegistry } from "../typechain-types";

// KYC Status enum values (must match Solidity enum order)
enum KYCStatus {
  NONE = 0,
  PENDING_RAVIP = 1,
  PENDING_CONSULAR = 2,
  ACTIVE = 3,
  SUSPENDED = 4,
  BLACKLISTED = 5,
}

describe("KYCRegistry", function () {
  let governance: GovernanceController;
  let kycRegistry: KYCRegistry;

  let bceao: SignerWithAddress;
  let mof: SignerWithAddress;
  let commBancaire: SignerWithAddress;
  let investor1: SignerWithAddress;
  let investor2: SignerWithAddress;
  let stranger: SignerWithAddress;

  beforeEach(async function () {
    [, bceao, mof, commBancaire, investor1, investor2, stranger] =
      await ethers.getSigners();

    const GCFactory = await ethers.getContractFactory("GovernanceController");
    governance = await GCFactory.deploy(bceao.address, mof.address, commBancaire.address);
    await governance.waitForDeployment();

    const KYCFactory = await ethers.getContractFactory("KYCRegistry");
    kycRegistry = await KYCFactory.deploy(await governance.getAddress());
    await kycRegistry.waitForDeployment();
  });

  // ---------------------------------------------------------------------------
  // Deployment
  // ---------------------------------------------------------------------------
  describe("Deployment", function () {
    it("links to the correct GovernanceController", async function () {
      expect(await kycRegistry.governance()).to.equal(await governance.getAddress());
    });

    it("all investors start with NONE status", async function () {
      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.NONE);
    });

    it("rejects zero governance address in constructor", async function () {
      const Factory = await ethers.getContractFactory("KYCRegistry");
      await expect(Factory.deploy(ethers.ZeroAddress)).to.be.revertedWith(
        "KYCRegistry: zero governance address"
      );
    });
  });

  // ---------------------------------------------------------------------------
  // Status Transitions
  // ---------------------------------------------------------------------------
  describe("Status transitions — Commission Bancaire", function () {
    it("sets NONE → PENDING_RAVIP", async function () {
      await expect(
        kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP)
      )
        .to.emit(kycRegistry, "KYCStatusSet")
        .withArgs(investor1.address, KYCStatus.NONE, KYCStatus.PENDING_RAVIP, commBancaire.address);

      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.PENDING_RAVIP);
    });

    it("sets NONE → PENDING_CONSULAR", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_CONSULAR);
      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.PENDING_CONSULAR);
    });

    it("transitions PENDING_RAVIP → ACTIVE", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE);
      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.ACTIVE);
    });

    it("transitions PENDING_CONSULAR → ACTIVE", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_CONSULAR);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE);
      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.ACTIVE);
    });

    it("transitions ACTIVE → SUSPENDED", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.SUSPENDED);
      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.SUSPENDED);
    });

    it("transitions ACTIVE → BLACKLISTED", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.BLACKLISTED);
      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.BLACKLISTED);
    });

    it("transitions SUSPENDED → ACTIVE (reinstatement after investigation)", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.SUSPENDED);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE);
      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.ACTIVE);
    });

    it("rejects invalid transition: NONE → ACTIVE", async function () {
      await expect(
        kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE)
      ).to.be.revertedWith("KYCRegistry: invalid transition from NONE");
    });

    it("rejects invalid transition: NONE → SUSPENDED", async function () {
      await expect(
        kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.SUSPENDED)
      ).to.be.revertedWith("KYCRegistry: invalid transition from NONE");
    });

    it("rejects invalid transition: PENDING_RAVIP → PENDING_CONSULAR", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      await expect(
        kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_CONSULAR)
      ).to.be.revertedWith("KYCRegistry: invalid transition from PENDING");
    });

    it("rejects transition out of BLACKLISTED by CommBancaire", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.BLACKLISTED);
      await expect(
        kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.SUSPENDED)
      ).to.be.revertedWith("KYCRegistry: BLACKLISTED status is permanent  -  use governance override");
    });

    it("non-CommBancaire cannot set status", async function () {
      await expect(
        kycRegistry.connect(stranger).setStatus(investor1.address, KYCStatus.PENDING_RAVIP)
      ).to.be.revertedWith("KYCRegistry: caller is not Commission Bancaire");
    });

    it("updates lastStatusUpdate timestamp on each transition", async function () {
      const before = await ethers.provider.getBlock("latest");
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      const lastUpdate = await kycRegistry.lastStatusUpdate(investor1.address);
      expect(lastUpdate).to.be.gte(BigInt(before!.timestamp));
    });
  });

  // ---------------------------------------------------------------------------
  // isActive
  // ---------------------------------------------------------------------------
  describe("isActive()", function () {
    it("returns false for NONE status", async function () {
      expect(await kycRegistry.isActive(investor1.address)).to.be.false;
    });

    it("returns false for PENDING_RAVIP", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      expect(await kycRegistry.isActive(investor1.address)).to.be.false;
    });

    it("returns true for ACTIVE with no AML flag", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE);
      expect(await kycRegistry.isActive(investor1.address)).to.be.true;
    });

    it("returns false for ACTIVE with AML flag", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE);
      const flagHash = ethers.keccak256(ethers.toUtf8Bytes("AML-FLAG-001"));
      await kycRegistry.connect(commBancaire).addAMLFlag(investor1.address, flagHash);
      expect(await kycRegistry.isActive(investor1.address)).to.be.false;
    });

    it("returns false for SUSPENDED", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.SUSPENDED);
      expect(await kycRegistry.isActive(investor1.address)).to.be.false;
    });
  });

  // ---------------------------------------------------------------------------
  // AML Flag Management
  // ---------------------------------------------------------------------------
  describe("AML Flag management", function () {
    const flagHash = ethers.keccak256(ethers.toUtf8Bytes("AML-CASE-2024-042-TYPOLOGY-3"));

    beforeEach(async function () {
      // Set investor1 to ACTIVE first
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.PENDING_RAVIP);
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.ACTIVE);
    });

    it("adds AML flag and auto-suspends an ACTIVE investor", async function () {
      await expect(kycRegistry.connect(commBancaire).addAMLFlag(investor1.address, flagHash))
        .to.emit(kycRegistry, "AMLFlagAdded")
        .withArgs(investor1.address, flagHash, commBancaire.address)
        .and.to.emit(kycRegistry, "KYCStatusSet")
        .withArgs(investor1.address, KYCStatus.ACTIVE, KYCStatus.SUSPENDED, commBancaire.address);

      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.SUSPENDED);
      expect(await kycRegistry.hasAMLFlag(investor1.address)).to.be.true;
      expect(await kycRegistry.getAMLFlag(investor1.address)).to.equal(flagHash);
    });

    it("does not auto-suspend an already-SUSPENDED investor when flagging", async function () {
      await kycRegistry.connect(commBancaire).setStatus(investor1.address, KYCStatus.SUSPENDED);
      // Should not emit a second KYCStatusSet
      const tx = await kycRegistry.connect(commBancaire).addAMLFlag(investor1.address, flagHash);
      const receipt = await tx.wait();
      const statusSetEvents = receipt!.logs.filter(
        (log) => log.topics[0] === kycRegistry.interface.getEvent("KYCStatusSet").topicHash
      );
      expect(statusSetEvents.length).to.equal(0);
    });

    it("removes AML flag successfully", async function () {
      await kycRegistry.connect(commBancaire).addAMLFlag(investor1.address, flagHash);
      await expect(kycRegistry.connect(commBancaire).removeAMLFlag(investor1.address))
        .to.emit(kycRegistry, "AMLFlagRemoved")
        .withArgs(investor1.address, commBancaire.address);

      expect(await kycRegistry.hasAMLFlag(investor1.address)).to.be.false;
      expect(await kycRegistry.getAMLFlag(investor1.address)).to.equal(ethers.ZeroHash);
    });

    it("status remains SUSPENDED after removing AML flag (manual reinstatement required)", async function () {
      await kycRegistry.connect(commBancaire).addAMLFlag(investor1.address, flagHash);
      await kycRegistry.connect(commBancaire).removeAMLFlag(investor1.address);
      // Status is still SUSPENDED
      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.SUSPENDED);
      // But isActive returns false (suspended, regardless of flag)
      expect(await kycRegistry.isActive(investor1.address)).to.be.false;
    });

    it("reverts removing a non-existent AML flag", async function () {
      await expect(
        kycRegistry.connect(commBancaire).removeAMLFlag(investor1.address)
      ).to.be.revertedWith("KYCRegistry: no AML flag to remove");
    });

    it("rejects empty flag hash", async function () {
      await expect(
        kycRegistry.connect(commBancaire).addAMLFlag(investor1.address, ethers.ZeroHash)
      ).to.be.revertedWith("KYCRegistry: empty flag hash");
    });

    it("non-CommBancaire cannot add AML flag", async function () {
      await expect(
        kycRegistry.connect(stranger).addAMLFlag(investor1.address, flagHash)
      ).to.be.revertedWith("KYCRegistry: caller is not Commission Bancaire");
    });
  });

  // ---------------------------------------------------------------------------
  // Governance Override
  // ---------------------------------------------------------------------------
  describe("Governance override", function () {
    it("GovernanceController can set any status, bypassing transition rules", async function () {
      // investor1 is NONE — governance can jump to BLACKLISTED directly
      const gcAddress = await governance.getAddress();
      // Impersonate governance contract
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);

      await expect(
        kycRegistry.connect(gcSigner).governanceSetStatus(investor1.address, KYCStatus.BLACKLISTED)
      )
        .to.emit(kycRegistry, "RegistryOverride")
        .withArgs(investor1.address, KYCStatus.BLACKLISTED, gcAddress);

      expect(await kycRegistry.getStatus(investor1.address)).to.equal(KYCStatus.BLACKLISTED);

      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);
    });

    it("non-governance cannot call governanceSetStatus", async function () {
      await expect(
        kycRegistry.connect(stranger).governanceSetStatus(investor1.address, KYCStatus.ACTIVE)
      ).to.be.revertedWith("KYCRegistry: only GovernanceController");
    });
  });
});

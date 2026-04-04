import { expect } from "chai";
import { ethers } from "hardhat";
import { SignerWithAddress } from "@nomicfoundation/hardhat-ethers/signers";
import {
  GovernanceController,
  KYCRegistry,
  SettlementToken,
} from "../typechain-types";

enum KYCStatus {
  NONE = 0,
  PENDING_RAVIP = 1,
  PENDING_CONSULAR = 2,
  ACTIVE = 3,
  SUSPENDED = 4,
  BLACKLISTED = 5,
}

describe("SettlementToken", function () {
  let governance: GovernanceController;
  let kycRegistry: KYCRegistry;
  let token: SettlementToken;

  let bceao: SignerWithAddress;
  let mof: SignerWithAddress;
  let commBancaire: SignerWithAddress;
  let issuingBank: SignerWithAddress;
  let investor1: SignerWithAddress;
  let investor2: SignerWithAddress;
  let stranger: SignerWithAddress;

  // Helper: activate a KYC address
  async function activateKYC(addr: string) {
    await kycRegistry.connect(commBancaire).setStatus(addr, KYCStatus.PENDING_RAVIP);
    await kycRegistry.connect(commBancaire).setStatus(addr, KYCStatus.ACTIVE);
  }

  // 1 XOF = 1_000_000 micro-XOF (6 decimals)
  const ONE_XOF = ethers.parseUnits("1", 6);
  const THOUSAND_XOF = ethers.parseUnits("1000", 6);
  const MILLION_XOF = ethers.parseUnits("1000000", 6);

  beforeEach(async function () {
    [, bceao, mof, commBancaire, issuingBank, investor1, investor2, stranger] =
      await ethers.getSigners();

    const GCFactory = await ethers.getContractFactory("GovernanceController");
    governance = await GCFactory.deploy(bceao.address, mof.address, commBancaire.address);
    await governance.waitForDeployment();

    const KYCFactory = await ethers.getContractFactory("KYCRegistry");
    kycRegistry = await KYCFactory.deploy(await governance.getAddress());
    await kycRegistry.waitForDeployment();

    const TokenFactory = await ethers.getContractFactory("SettlementToken");
    token = await TokenFactory.deploy(
      await governance.getAddress(),
      await kycRegistry.getAddress(),
      issuingBank.address
    );
    await token.waitForDeployment();

    // KYC-activate both investors by default
    await activateKYC(investor1.address);
    await activateKYC(investor2.address);
  });

  // ---------------------------------------------------------------------------
  // Deployment
  // ---------------------------------------------------------------------------
  describe("Deployment", function () {
    it("has correct name and symbol", async function () {
      expect(await token.name()).to.equal("Financeall XOF");
      expect(await token.symbol()).to.equal("fXOF");
    });

    it("uses 6 decimals", async function () {
      expect(await token.decimals()).to.equal(6);
    });

    it("starts with zero total supply", async function () {
      expect(await token.totalSupply()).to.equal(0n);
    });

    it("sets the issuing bank correctly", async function () {
      expect(await token.issuingBank()).to.equal(issuingBank.address);
    });
  });

  // ---------------------------------------------------------------------------
  // Mint
  // ---------------------------------------------------------------------------
  describe("mint()", function () {
    it("issuing bank mints to a KYC-active investor", async function () {
      await expect(token.connect(issuingBank).mint(investor1.address, THOUSAND_XOF))
        .to.emit(token, "Mint")
        .withArgs(investor1.address, THOUSAND_XOF, issuingBank.address)
        .and.to.emit(token, "Transfer")
        .withArgs(ethers.ZeroAddress, investor1.address, THOUSAND_XOF);

      expect(await token.balanceOf(investor1.address)).to.equal(THOUSAND_XOF);
      expect(await token.totalSupply()).to.equal(THOUSAND_XOF);
    });

    it("reverts if minting to non-KYC-active address", async function () {
      await expect(
        token.connect(issuingBank).mint(stranger.address, THOUSAND_XOF)
      ).to.be.revertedWith("SettlementToken: recipient not KYC-active");
    });

    it("reverts if non-issuing-bank tries to mint", async function () {
      await expect(
        token.connect(stranger).mint(investor1.address, THOUSAND_XOF)
      ).to.be.revertedWith("SettlementToken: caller is not the issuing bank");
    });

    it("reverts on zero mint amount", async function () {
      await expect(
        token.connect(issuingBank).mint(investor1.address, 0)
      ).to.be.revertedWith("SettlementToken: zero mint amount");
    });

    it("reverts minting to a frozen account", async function () {
      // Freeze investor1 via governance (impersonate governance)
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);
      await token.connect(gcSigner).freeze(investor1.address);
      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);

      await expect(
        token.connect(issuingBank).mint(investor1.address, THOUSAND_XOF)
      ).to.be.revertedWith("SettlementToken: recipient account is frozen");
    });

    it("reverts when platform is paused", async function () {
      const tokenAddress = await token.getAddress();
      // Pause via 2-of-3 governance
      await governance.connect(bceao).pause(tokenAddress);
      await governance.connect(mof).approveProposal(0);

      await expect(
        token.connect(issuingBank).mint(investor1.address, THOUSAND_XOF)
      ).to.be.revertedWith("SettlementToken: token contract is paused");
    });
  });

  // ---------------------------------------------------------------------------
  // Burn
  // ---------------------------------------------------------------------------
  describe("burn()", function () {
    beforeEach(async function () {
      await token.connect(issuingBank).mint(investor1.address, MILLION_XOF);
    });

    it("issuing bank burns tokens from an account", async function () {
      await expect(token.connect(issuingBank).burn(investor1.address, THOUSAND_XOF))
        .to.emit(token, "Burn")
        .withArgs(investor1.address, THOUSAND_XOF, issuingBank.address)
        .and.to.emit(token, "Transfer")
        .withArgs(investor1.address, ethers.ZeroAddress, THOUSAND_XOF);

      expect(await token.balanceOf(investor1.address)).to.equal(MILLION_XOF - THOUSAND_XOF);
    });

    it("reverts on zero burn amount", async function () {
      await expect(
        token.connect(issuingBank).burn(investor1.address, 0)
      ).to.be.revertedWith("SettlementToken: zero burn amount");
    });

    it("reverts if non-issuing-bank tries to burn", async function () {
      await expect(
        token.connect(stranger).burn(investor1.address, THOUSAND_XOF)
      ).to.be.revertedWith("SettlementToken: caller is not the issuing bank");
    });

    it("reverts burning from a frozen account", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);
      await token.connect(gcSigner).freeze(investor1.address);
      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);

      await expect(
        token.connect(issuingBank).burn(investor1.address, THOUSAND_XOF)
      ).to.be.revertedWith("SettlementToken: account is frozen");
    });
  });

  // ---------------------------------------------------------------------------
  // Transfer with KYC Check
  // ---------------------------------------------------------------------------
  describe("transfer() — KYC gate", function () {
    beforeEach(async function () {
      await token.connect(issuingBank).mint(investor1.address, MILLION_XOF);
    });

    it("allows transfer between two KYC-active investors", async function () {
      await expect(token.connect(investor1).transfer(investor2.address, THOUSAND_XOF))
        .to.emit(token, "Transfer")
        .withArgs(investor1.address, investor2.address, THOUSAND_XOF);

      expect(await token.balanceOf(investor2.address)).to.equal(THOUSAND_XOF);
    });

    it("reverts transfer when sender is not KYC-active", async function () {
      // Mint directly to stranger by KYC activating then de-activating
      await activateKYC(stranger.address);
      await token.connect(issuingBank).mint(stranger.address, THOUSAND_XOF);
      // Suspend stranger
      await kycRegistry.connect(commBancaire).setStatus(stranger.address, KYCStatus.SUSPENDED);

      await expect(
        token.connect(stranger).transfer(investor1.address, ONE_XOF)
      ).to.be.revertedWith("SettlementToken: sender not KYC-active");
    });

    it("reverts transfer when recipient is not KYC-active", async function () {
      await expect(
        token.connect(investor1).transfer(stranger.address, ONE_XOF)
      ).to.be.revertedWith("SettlementToken: recipient not KYC-active");
    });

    it("reverts transfer from frozen sender", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);
      await token.connect(gcSigner).freeze(investor1.address);
      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);

      await expect(
        token.connect(investor1).transfer(investor2.address, ONE_XOF)
      ).to.be.revertedWith("SettlementToken: sender account is frozen");
    });

    it("reverts transfer to frozen recipient", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);
      await token.connect(gcSigner).freeze(investor2.address);
      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);

      await expect(
        token.connect(investor1).transfer(investor2.address, ONE_XOF)
      ).to.be.revertedWith("SettlementToken: recipient account is frozen");
    });
  });

  // ---------------------------------------------------------------------------
  // Freeze / Unfreeze
  // ---------------------------------------------------------------------------
  describe("freeze() / unfreeze()", function () {
    async function getGCSigner() {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      return ethers.getSigner(gcAddress);
    }

    it("GovernanceController can freeze an account", async function () {
      const gcSigner = await getGCSigner();
      await expect(token.connect(gcSigner).freeze(investor1.address))
        .to.emit(token, "AccountFrozen")
        .withArgs(investor1.address, await governance.getAddress());

      expect(await token.isFrozen(investor1.address)).to.be.true;
      await ethers.provider.send("hardhat_stopImpersonatingAccount", [await governance.getAddress()]);
    });

    it("GovernanceController can unfreeze an account", async function () {
      const gcSigner = await getGCSigner();
      await token.connect(gcSigner).freeze(investor1.address);
      await expect(token.connect(gcSigner).unfreeze(investor1.address))
        .to.emit(token, "AccountUnfrozen")
        .withArgs(investor1.address, await governance.getAddress());

      expect(await token.isFrozen(investor1.address)).to.be.false;
      await ethers.provider.send("hardhat_stopImpersonatingAccount", [await governance.getAddress()]);
    });

    it("non-governance cannot freeze", async function () {
      await expect(
        token.connect(stranger).freeze(investor1.address)
      ).to.be.revertedWith("SettlementToken: caller is not GovernanceController");
    });

    it("reverts freezing already-frozen account", async function () {
      const gcSigner = await getGCSigner();
      await token.connect(gcSigner).freeze(investor1.address);
      await expect(token.connect(gcSigner).freeze(investor1.address)).to.be.revertedWith(
        "SettlementToken: account already frozen"
      );
      await ethers.provider.send("hardhat_stopImpersonatingAccount", [await governance.getAddress()]);
    });
  });

  // ---------------------------------------------------------------------------
  // Governance Force Transfer
  // ---------------------------------------------------------------------------
  describe("governanceForceTransfer()", function () {
    beforeEach(async function () {
      await token.connect(issuingBank).mint(investor1.address, MILLION_XOF);
    });

    it("governance can force-transfer tokens bypassing KYC/freeze", async function () {
      // Freeze investor1 — normally transfers from frozen accounts are blocked
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);
      await token.connect(gcSigner).freeze(investor1.address);

      await expect(
        token.connect(gcSigner).governanceForceTransfer(investor1.address, investor2.address, THOUSAND_XOF)
      )
        .to.emit(token, "ForceTransferExecuted")
        .withArgs(investor1.address, investor2.address, THOUSAND_XOF);

      expect(await token.balanceOf(investor2.address)).to.equal(THOUSAND_XOF);
      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);
    });

    it("non-governance cannot call governanceForceTransfer", async function () {
      await expect(
        token.connect(stranger).governanceForceTransfer(investor1.address, investor2.address, ONE_XOF)
      ).to.be.revertedWith("SettlementToken: caller is not GovernanceController");
    });
  });

  // ---------------------------------------------------------------------------
  // ERC-20 allowance / transferFrom
  // ---------------------------------------------------------------------------
  describe("ERC-20 transferFrom with KYC", function () {
    beforeEach(async function () {
      await token.connect(issuingBank).mint(investor1.address, MILLION_XOF);
    });

    it("allows approved transferFrom between KYC-active parties", async function () {
      await token.connect(investor1).approve(investor2.address, THOUSAND_XOF);
      await expect(
        token.connect(investor2).transferFrom(investor1.address, investor2.address, THOUSAND_XOF)
      )
        .to.emit(token, "Transfer")
        .withArgs(investor1.address, investor2.address, THOUSAND_XOF);
    });

    it("reverts transferFrom if recipient is not KYC-active", async function () {
      await token.connect(investor1).approve(stranger.address, THOUSAND_XOF);
      await expect(
        token.connect(stranger).transferFrom(investor1.address, stranger.address, ONE_XOF)
      ).to.be.revertedWith("SettlementToken: recipient not KYC-active");
    });
  });
});

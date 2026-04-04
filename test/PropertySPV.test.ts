import { expect } from "chai";
import { ethers } from "hardhat";
import { SignerWithAddress } from "@nomicfoundation/hardhat-ethers/signers";
import {
  GovernanceController,
  KYCRegistry,
  SettlementToken,
  PropertySPV,
} from "../typechain-types";

enum KYCStatus {
  NONE = 0,
  PENDING_RAVIP = 1,
  PENDING_CONSULAR = 2,
  ACTIVE = 3,
  SUSPENDED = 4,
  BLACKLISTED = 5,
}

describe("PropertySPV", function () {
  let governance: GovernanceController;
  let kycRegistry: KYCRegistry;
  let settlementToken: SettlementToken;
  let spv: PropertySPV;

  let bceao: SignerWithAddress;
  let mof: SignerWithAddress;
  let commBancaire: SignerWithAddress;
  let issuingBank: SignerWithAddress;
  let operator: SignerWithAddress;
  let investor1: SignerWithAddress;
  let investor2: SignerWithAddress;
  let investor3: SignerWithAddress;
  let liquidationRecipient: SignerWithAddress;
  let stranger: SignerWithAddress;

  const PROPERTY_ID = ethers.keccak256(ethers.toUtf8Bytes("ANC-BJ-COT-2024-00142"));
  const PROPERTY_VALUE_XOF = 500_000_000n; // 500 million XOF
  const TOTAL_SHARES = 10_000n;
  const INVESTOR1_SHARES = 6_000n; // 60%
  const INVESTOR2_SHARES = 4_000n; // 40%

  const ONE_FXOF = ethers.parseUnits("1", 6);
  const MILLION_FXOF = ethers.parseUnits("1000000", 6);

  async function activateKYC(addr: string) {
    await kycRegistry.connect(commBancaire).setStatus(addr, KYCStatus.PENDING_RAVIP);
    await kycRegistry.connect(commBancaire).setStatus(addr, KYCStatus.ACTIVE);
  }

  beforeEach(async function () {
    [, bceao, mof, commBancaire, issuingBank, operator, investor1, investor2, investor3, liquidationRecipient, stranger] =
      await ethers.getSigners();

    const GCFactory = await ethers.getContractFactory("GovernanceController");
    governance = await GCFactory.deploy(bceao.address, mof.address, commBancaire.address);
    await governance.waitForDeployment();

    const KYCFactory = await ethers.getContractFactory("KYCRegistry");
    kycRegistry = await KYCFactory.deploy(await governance.getAddress());
    await kycRegistry.waitForDeployment();

    const STFactory = await ethers.getContractFactory("SettlementToken");
    settlementToken = await STFactory.deploy(
      await governance.getAddress(),
      await kycRegistry.getAddress(),
      issuingBank.address
    );
    await settlementToken.waitForDeployment();

    // KYC-activate all participants
    await activateKYC(investor1.address);
    await activateKYC(investor2.address);
    await activateKYC(investor3.address);
    await activateKYC(operator.address);
    await activateKYC(liquidationRecipient.address);

    const SPVFactory = await ethers.getContractFactory("PropertySPV");
    spv = await SPVFactory.deploy(
      await governance.getAddress(),
      await kycRegistry.getAddress(),
      await settlementToken.getAddress(),
      PROPERTY_ID,
      PROPERTY_VALUE_XOF,
      operator.address,
      [investor1.address, investor2.address],
      [INVESTOR1_SHARES, INVESTOR2_SHARES],
      "Cotonou Office Tower A",
      "SPV-COT-A"
    );
    await spv.waitForDeployment();

    // Mint settlement tokens to operator (for dividends — enough for multiple distributions)
    await settlementToken.connect(issuingBank).mint(operator.address, MILLION_FXOF * 100n);
  });

  // ---------------------------------------------------------------------------
  // Deployment
  // ---------------------------------------------------------------------------
  describe("Deployment", function () {
    it("stores property metadata correctly", async function () {
      expect(await spv.propertyId()).to.equal(PROPERTY_ID);
      expect(await spv.propertyValueXOF()).to.equal(PROPERTY_VALUE_XOF);
      expect(await spv.operator()).to.equal(operator.address);
    });

    it("mints initial shares to specified holders", async function () {
      expect(await spv.balanceOf(investor1.address)).to.equal(INVESTOR1_SHARES);
      expect(await spv.balanceOf(investor2.address)).to.equal(INVESTOR2_SHARES);
      expect(await spv.totalSupply()).to.equal(TOTAL_SHARES);
    });

    it("has 0 decimals", async function () {
      expect(await spv.decimals()).to.equal(0);
    });

    it("populates holder registry on construction", async function () {
      const holders = await spv.getHolders();
      expect(holders).to.include(investor1.address);
      expect(holders).to.include(investor2.address);
      expect(holders.length).to.equal(2);
    });
  });

  // ---------------------------------------------------------------------------
  // Dividend Distribution
  // ---------------------------------------------------------------------------
  describe("distributeDividend()", function () {
    const DIVIDEND_FXOF = ethers.parseUnits("10000000", 6); // 10M XOF in fXOF

    it("distributes dividends pro-rata to all holders", async function () {
      await settlementToken.connect(operator).approve(await spv.getAddress(), DIVIDEND_FXOF);

      await expect(spv.connect(operator).distributeDividend(DIVIDEND_FXOF))
        .to.emit(spv, "DividendDistributed")
        .withArgs(1n, DIVIDEND_FXOF, await ethers.provider.getBlock("latest").then(b => b!.timestamp + 1));

      // investor1: 60% = 6M XOF
      const investor1Expected = (INVESTOR1_SHARES * DIVIDEND_FXOF) / TOTAL_SHARES;
      // investor2: 40% = 4M XOF
      const investor2Expected = (INVESTOR2_SHARES * DIVIDEND_FXOF) / TOTAL_SHARES;

      expect(await settlementToken.balanceOf(investor1.address)).to.equal(investor1Expected);
      expect(await settlementToken.balanceOf(investor2.address)).to.equal(investor2Expected);
    });

    it("increments dividendCount", async function () {
      await settlementToken.connect(operator).approve(await spv.getAddress(), DIVIDEND_FXOF * 3n);
      await spv.connect(operator).distributeDividend(DIVIDEND_FXOF);
      await spv.connect(operator).distributeDividend(DIVIDEND_FXOF);
      expect(await spv.dividendCount()).to.equal(2n);
    });

    it("skips frozen holders during distribution", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);
      await spv.connect(gcSigner).freeze(investor1.address);
      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);

      await settlementToken.connect(operator).approve(await spv.getAddress(), DIVIDEND_FXOF);
      await spv.connect(operator).distributeDividend(DIVIDEND_FXOF);

      // investor1 is frozen — no dividend
      expect(await settlementToken.balanceOf(investor1.address)).to.equal(0n);
      // investor2 receives their share
      const investor2Expected = (INVESTOR2_SHARES * DIVIDEND_FXOF) / TOTAL_SHARES;
      expect(await settlementToken.balanceOf(investor2.address)).to.equal(investor2Expected);
    });

    it("reverts if non-operator calls distributeDividend", async function () {
      await expect(spv.connect(stranger).distributeDividend(DIVIDEND_FXOF)).to.be.revertedWith(
        "PropertySPV: caller is not the operator"
      );
    });

    it("reverts with zero amount", async function () {
      await expect(spv.connect(operator).distributeDividend(0n)).to.be.revertedWith(
        "PropertySPV: zero dividend amount"
      );
    });

    it("reverts with insufficient allowance", async function () {
      await expect(spv.connect(operator).distributeDividend(DIVIDEND_FXOF)).to.be.revertedWith(
        "PropertySPV: insufficient fXOF allowance for dividend"
      );
    });
  });

  // ---------------------------------------------------------------------------
  // Property Value Update
  // ---------------------------------------------------------------------------
  describe("updatePropertyValue()", function () {
    it("operator can update property value", async function () {
      const newValue = 600_000_000n;
      await expect(spv.connect(operator).updatePropertyValue(newValue))
        .to.emit(spv, "PropertyValueUpdated")
        .withArgs(PROPERTY_VALUE_XOF, newValue, operator.address);

      expect(await spv.propertyValueXOF()).to.equal(newValue);
    });

    it("reverts if non-operator updates property value", async function () {
      await expect(
        spv.connect(stranger).updatePropertyValue(600_000_000n)
      ).to.be.revertedWith("PropertySPV: caller is not the operator");
    });

    it("reverts on zero value", async function () {
      await expect(
        spv.connect(operator).updatePropertyValue(0n)
      ).to.be.revertedWith("PropertySPV: zero property value");
    });
  });

  // ---------------------------------------------------------------------------
  // Share Value Calculation
  // ---------------------------------------------------------------------------
  describe("shareValue()", function () {
    it("calculates share value correctly", async function () {
      // Total value 500M XOF / 10,000 shares = 50,000 XOF per share
      const oneShareValue = await spv.shareValue(1n);
      expect(oneShareValue).to.equal(50_000n);

      const hundredShareValue = await spv.shareValue(100n);
      expect(hundredShareValue).to.equal(5_000_000n);
    });
  });

  // ---------------------------------------------------------------------------
  // Force Liquidation
  // ---------------------------------------------------------------------------
  describe("forceLiquidate()", function () {
    it("governance can force-liquidate a holder's shares to a recipient", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);

      await expect(
        spv.connect(gcSigner).forceLiquidate(investor1.address, liquidationRecipient.address)
      )
        .to.emit(spv, "ForceLiquidated")
        .withArgs(investor1.address, INVESTOR1_SHARES, liquidationRecipient.address, gcAddress);

      expect(await spv.balanceOf(investor1.address)).to.equal(0n);
      expect(await spv.balanceOf(liquidationRecipient.address)).to.equal(INVESTOR1_SHARES);

      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);
    });

    it("adds recipient to holder registry after liquidation", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);

      await spv.connect(gcSigner).forceLiquidate(investor1.address, liquidationRecipient.address);
      const holders = await spv.getHolders();
      expect(holders).to.include(liquidationRecipient.address);

      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);
    });

    it("reverts if non-governance tries to force liquidate", async function () {
      await expect(
        spv.connect(stranger).forceLiquidate(investor1.address, liquidationRecipient.address)
      ).to.be.revertedWith("PropertySPV: caller is not GovernanceController");
    });

    it("reverts if holder has no shares", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);

      await expect(
        spv.connect(gcSigner).forceLiquidate(stranger.address, liquidationRecipient.address)
      ).to.be.revertedWith("PropertySPV: holder has no shares");

      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);
    });
  });

  // ---------------------------------------------------------------------------
  // KYC-gated Transfers
  // ---------------------------------------------------------------------------
  describe("KYC-gated share transfers", function () {
    it("KYC-active investor can transfer shares", async function () {
      await expect(spv.connect(investor1).transfer(investor3.address, 1000n))
        .to.emit(spv, "Transfer")
        .withArgs(investor1.address, investor3.address, 1000n);

      expect(await spv.balanceOf(investor3.address)).to.equal(1000n);
      expect(await spv.balanceOf(investor1.address)).to.equal(INVESTOR1_SHARES - 1000n);
    });

    it("reverts transfer to non-KYC-active address", async function () {
      await expect(
        spv.connect(investor1).transfer(stranger.address, 100n)
      ).to.be.revertedWith("PropertySPV: recipient not KYC-active");
    });

    it("new holder from transfer is added to holder registry", async function () {
      await spv.connect(investor1).transfer(investor3.address, 500n);
      const holders = await spv.getHolders();
      expect(holders).to.include(investor3.address);
    });
  });

  // ---------------------------------------------------------------------------
  // Platform Pause
  // ---------------------------------------------------------------------------
  describe("Platform pause", function () {
    it("paused SPV blocks dividend distribution", async function () {
      const spvAddress = await spv.getAddress();
      await governance.connect(bceao).pause(spvAddress);
      await governance.connect(mof).approveProposal(0);

      const DIVIDEND_FXOF = ethers.parseUnits("10000000", 6);
      await settlementToken.connect(operator).approve(spvAddress, DIVIDEND_FXOF);

      await expect(spv.connect(operator).distributeDividend(DIVIDEND_FXOF)).to.be.revertedWith(
        "PropertySPV: SPV is paused"
      );
    });
  });
});

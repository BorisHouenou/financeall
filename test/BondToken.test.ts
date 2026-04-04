import { expect } from "chai";
import { ethers } from "hardhat";
import { time } from "@nomicfoundation/hardhat-network-helpers";
import { SignerWithAddress } from "@nomicfoundation/hardhat-ethers/signers";
import {
  GovernanceController,
  KYCRegistry,
  SettlementToken,
  BondToken,
} from "../typechain-types";

enum KYCStatus {
  NONE = 0,
  PENDING_RAVIP = 1,
  PENDING_CONSULAR = 2,
  ACTIVE = 3,
  SUSPENDED = 4,
  BLACKLISTED = 5,
}

describe("BondToken", function () {
  let governance: GovernanceController;
  let kycRegistry: KYCRegistry;
  let settlementToken: SettlementToken;
  let bond: BondToken;

  let bceao: SignerWithAddress;
  let mof: SignerWithAddress;
  let commBancaire: SignerWithAddress;
  let issuingBank: SignerWithAddress;
  let investor1: SignerWithAddress;
  let investor2: SignerWithAddress;
  let investor3: SignerWithAddress;
  let stranger: SignerWithAddress;

  // Bond parameters
  const ISSUER_ID = ethers.keccak256(ethers.toUtf8Bytes("OAT-BJ-2028-Q1"));
  const FACE_VALUE = 10_000n;        // 10,000 XOF per bond
  const COUPON_RATE_BPS = 650n;      // 6.50% annual
  let MATURITY_DATE: bigint;

  // fXOF units
  const ONE_FXOF = ethers.parseUnits("1", 6);
  const MILLION_FXOF = ethers.parseUnits("1000000", 6);

  async function activateKYC(addr: string) {
    await kycRegistry.connect(commBancaire).setStatus(addr, KYCStatus.PENDING_RAVIP);
    await kycRegistry.connect(commBancaire).setStatus(addr, KYCStatus.ACTIVE);
  }

  async function mintSettlement(to: SignerWithAddress, amount: bigint) {
    await settlementToken.connect(issuingBank).mint(to.address, amount);
  }

  beforeEach(async function () {
    [, bceao, mof, commBancaire, issuingBank, investor1, investor2, investor3, stranger] =
      await ethers.getSigners();

    const now = BigInt(await time.latest());
    MATURITY_DATE = now + BigInt(3 * 365 * 24 * 60 * 60); // 3 years from now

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

    const BondFactory = await ethers.getContractFactory("BondToken");
    bond = await BondFactory.deploy(
      await governance.getAddress(),
      await kycRegistry.getAddress(),
      await settlementToken.getAddress(),
      ISSUER_ID,
      FACE_VALUE,
      COUPON_RATE_BPS,
      MATURITY_DATE,
      "Benin OAT 2028 Q1",
      "OAT-BJ-28Q1"
    );
    await bond.waitForDeployment();

    // KYC-activate all test accounts
    await activateKYC(investor1.address);
    await activateKYC(investor2.address);
    await activateKYC(investor3.address);
    await activateKYC(mof.address);

    // Mint settlement tokens to MoF (for coupon and redemption payments)
    await mintSettlement(mof, MILLION_FXOF * 100n);
  });

  // ---------------------------------------------------------------------------
  // Deployment
  // ---------------------------------------------------------------------------
  describe("Deployment", function () {
    it("stores bond parameters correctly", async function () {
      expect(await bond.issuerId()).to.equal(ISSUER_ID);
      expect(await bond.faceValue()).to.equal(FACE_VALUE);
      expect(await bond.couponRateBps()).to.equal(COUPON_RATE_BPS);
      expect(await bond.maturityDate()).to.equal(MATURITY_DATE);
    });

    it("has 0 decimals (indivisible bonds)", async function () {
      expect(await bond.decimals()).to.equal(0);
    });

    it("starts with zero supply", async function () {
      expect(await bond.totalSupply()).to.equal(0n);
    });

    it("rejects past maturity date", async function () {
      const Factory = await ethers.getContractFactory("BondToken");
      const pastDate = BigInt(await time.latest()) - 1000n;
      await expect(
        Factory.deploy(
          await governance.getAddress(),
          await kycRegistry.getAddress(),
          await settlementToken.getAddress(),
          ISSUER_ID,
          FACE_VALUE,
          COUPON_RATE_BPS,
          pastDate,
          "Test Bond",
          "TB"
        )
      ).to.be.revertedWith("BondToken: maturity must be in future");
    });
  });

  // ---------------------------------------------------------------------------
  // Bond Issuance
  // ---------------------------------------------------------------------------
  describe("issueBond()", function () {
    it("MoF can issue bonds to a KYC-active investor", async function () {
      await expect(bond.connect(mof).issueBond(investor1.address, 100n))
        .to.emit(bond, "BondIssued")
        .withArgs(investor1.address, 100n, mof.address);

      expect(await bond.balanceOf(investor1.address)).to.equal(100n);
      expect(await bond.totalSupply()).to.equal(100n);
    });

    it("adds investor to holder registry", async function () {
      await bond.connect(mof).issueBond(investor1.address, 50n);
      const holders = await bond.getHolders();
      expect(holders).to.include(investor1.address);
    });

    it("reverts if non-MoF tries to issue", async function () {
      await expect(bond.connect(bceao).issueBond(investor1.address, 100n)).to.be.revertedWith(
        "BondToken: caller is not Ministry of Finance"
      );
    });

    it("reverts issuing to non-KYC-active investor", async function () {
      await expect(bond.connect(mof).issueBond(stranger.address, 100n)).to.be.revertedWith(
        "BondToken: recipient not KYC-active"
      );
    });

    it("reverts zero quantity", async function () {
      await expect(bond.connect(mof).issueBond(investor1.address, 0n)).to.be.revertedWith(
        "BondToken: zero quantity"
      );
    });
  });

  // ---------------------------------------------------------------------------
  // Coupon Payment
  // ---------------------------------------------------------------------------
  describe("payCoupon()", function () {
    const BONDS_INVESTOR1 = 60n;
    const BONDS_INVESTOR2 = 40n;
    const TOTAL_BONDS = BONDS_INVESTOR1 + BONDS_INVESTOR2;

    beforeEach(async function () {
      await bond.connect(mof).issueBond(investor1.address, BONDS_INVESTOR1);
      await bond.connect(mof).issueBond(investor2.address, BONDS_INVESTOR2);
    });

    it("distributes coupon pro-rata to all holders", async function () {
      // Total coupon = 100 bonds * 10,000 XOF * 6.50% = 65,000 XOF = 65,000 * 1e6 fXOF
      const totalCouponFXOF = (TOTAL_BONDS * FACE_VALUE * COUPON_RATE_BPS) / 10000n * ONE_FXOF;

      // MoF approves bond contract to pull fXOF for coupon
      await settlementToken.connect(mof).approve(await bond.getAddress(), totalCouponFXOF);

      await expect(bond.connect(mof).payCoupon())
        .to.emit(bond, "CouponPaid")
        .withArgs(1n, totalCouponFXOF, await time.latest() + 1);

      // investor1 holds 60% → 60% of 65,000 XOF
      const investor1Coupon = (BONDS_INVESTOR1 * totalCouponFXOF) / TOTAL_BONDS;
      const investor2Coupon = (BONDS_INVESTOR2 * totalCouponFXOF) / TOTAL_BONDS;

      expect(await settlementToken.balanceOf(investor1.address)).to.equal(investor1Coupon);
      expect(await settlementToken.balanceOf(investor2.address)).to.equal(investor2Coupon);
    });

    it("increments couponPaymentCount", async function () {
      const totalCouponFXOF = (TOTAL_BONDS * FACE_VALUE * COUPON_RATE_BPS) / 10000n * ONE_FXOF;
      await settlementToken.connect(mof).approve(await bond.getAddress(), totalCouponFXOF * 3n);

      await bond.connect(mof).payCoupon();
      await bond.connect(mof).payCoupon();
      expect(await bond.couponPaymentCount()).to.equal(2n);
    });

    it("reverts if MoF has insufficient allowance", async function () {
      await expect(bond.connect(mof).payCoupon()).to.be.revertedWith(
        "BondToken: insufficient fXOF allowance for coupon payment"
      );
    });

    it("reverts if called by non-MoF", async function () {
      await expect(bond.connect(bceao).payCoupon()).to.be.revertedWith(
        "BondToken: caller is not Ministry of Finance"
      );
    });

    it("skips frozen holders during coupon distribution", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);
      await bond.connect(gcSigner).freeze(investor1.address);
      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);

      const totalCouponFXOF = (TOTAL_BONDS * FACE_VALUE * COUPON_RATE_BPS) / 10000n * ONE_FXOF;
      await settlementToken.connect(mof).approve(await bond.getAddress(), totalCouponFXOF);
      await bond.connect(mof).payCoupon();

      // investor1 is frozen — receives nothing
      expect(await settlementToken.balanceOf(investor1.address)).to.equal(0n);
      // investor2 receives their share
      const investor2Coupon = (BONDS_INVESTOR2 * totalCouponFXOF) / TOTAL_BONDS;
      expect(await settlementToken.balanceOf(investor2.address)).to.equal(investor2Coupon);
    });
  });

  // ---------------------------------------------------------------------------
  // Maturity Redemption
  // ---------------------------------------------------------------------------
  describe("redeemAtMaturity()", function () {
    const BONDS_INVESTOR1 = 30n;
    const BONDS_INVESTOR2 = 70n;
    const TOTAL_BONDS = BONDS_INVESTOR1 + BONDS_INVESTOR2;

    beforeEach(async function () {
      await bond.connect(mof).issueBond(investor1.address, BONDS_INVESTOR1);
      await bond.connect(mof).issueBond(investor2.address, BONDS_INVESTOR2);
    });

    it("redeems all bonds at maturity and pays face value in fXOF", async function () {
      // Total face value: 100 bonds * 10,000 XOF * 1e6 fXOF
      const totalFaceValueFXOF = TOTAL_BONDS * FACE_VALUE * ONE_FXOF;
      await settlementToken.connect(mof).approve(await bond.getAddress(), totalFaceValueFXOF);

      // Fast-forward to maturity
      await time.increaseTo(MATURITY_DATE);

      await expect(bond.connect(mof).redeemAtMaturity())
        .to.emit(bond, "MaturityRedemption");

      // All bonds burned
      expect(await bond.totalSupply()).to.equal(0n);
      expect(await bond.balanceOf(investor1.address)).to.equal(0n);
      expect(await bond.balanceOf(investor2.address)).to.equal(0n);

      // Face value paid in fXOF
      expect(await settlementToken.balanceOf(investor1.address)).to.equal(
        BONDS_INVESTOR1 * FACE_VALUE * ONE_FXOF
      );
      expect(await settlementToken.balanceOf(investor2.address)).to.equal(
        BONDS_INVESTOR2 * FACE_VALUE * ONE_FXOF
      );

      expect(await bond.maturityRedeemed()).to.be.true;
    });

    it("reverts if called before maturity", async function () {
      const totalFaceValueFXOF = TOTAL_BONDS * FACE_VALUE * ONE_FXOF;
      await settlementToken.connect(mof).approve(await bond.getAddress(), totalFaceValueFXOF);
      await expect(bond.connect(mof).redeemAtMaturity()).to.be.revertedWith(
        "BondToken: bond has not matured yet"
      );
    });

    it("reverts if called twice (already redeemed)", async function () {
      const totalFaceValueFXOF = TOTAL_BONDS * FACE_VALUE * ONE_FXOF;
      await settlementToken.connect(mof).approve(await bond.getAddress(), totalFaceValueFXOF);
      await time.increaseTo(MATURITY_DATE);
      await bond.connect(mof).redeemAtMaturity();
      await expect(bond.connect(mof).redeemAtMaturity()).to.be.revertedWith(
        "BondToken: bond has already been redeemed at maturity"
      );
    });

    it("reverts if called by non-MoF", async function () {
      await time.increaseTo(MATURITY_DATE);
      await expect(bond.connect(bceao).redeemAtMaturity()).to.be.revertedWith(
        "BondToken: caller is not Ministry of Finance"
      );
    });
  });

  // ---------------------------------------------------------------------------
  // Secondary Market Transfer (KYC Gate)
  // ---------------------------------------------------------------------------
  describe("Secondary market transfers", function () {
    it("KYC-active investor can transfer bonds to another KYC-active investor", async function () {
      await bond.connect(mof).issueBond(investor1.address, 50n);
      await expect(bond.connect(investor1).transfer(investor2.address, 25n))
        .to.emit(bond, "Transfer")
        .withArgs(investor1.address, investor2.address, 25n);

      expect(await bond.balanceOf(investor2.address)).to.equal(25n);
    });

    it("reverts transfer to non-KYC-active recipient", async function () {
      await bond.connect(mof).issueBond(investor1.address, 50n);
      await expect(bond.connect(investor1).transfer(stranger.address, 10n)).to.be.revertedWith(
        "BondToken: recipient not KYC-active"
      );
    });

    it("new holder from transfer is added to holder registry", async function () {
      await bond.connect(mof).issueBond(investor1.address, 50n);
      await bond.connect(investor1).transfer(investor3.address, 20n);
      const holders = await bond.getHolders();
      expect(holders).to.include(investor3.address);
    });
  });

  // ---------------------------------------------------------------------------
  // isMatured
  // ---------------------------------------------------------------------------
  describe("isMatured()", function () {
    it("returns false before maturity", async function () {
      expect(await bond.isMatured()).to.be.false;
    });

    it("returns true after maturity date", async function () {
      await time.increaseTo(MATURITY_DATE);
      expect(await bond.isMatured()).to.be.true;
    });
  });
});

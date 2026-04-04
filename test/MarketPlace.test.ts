import { expect } from "chai";
import { ethers } from "hardhat";
import { time } from "@nomicfoundation/hardhat-network-helpers";
import { SignerWithAddress } from "@nomicfoundation/hardhat-ethers/signers";
import {
  GovernanceController,
  KYCRegistry,
  SettlementToken,
  BondToken,
  MarketPlace,
} from "../typechain-types";

enum KYCStatus {
  NONE = 0,
  PENDING_RAVIP = 1,
  PENDING_CONSULAR = 2,
  ACTIVE = 3,
  SUSPENDED = 4,
  BLACKLISTED = 5,
}

describe("MarketPlace", function () {
  let governance: GovernanceController;
  let kycRegistry: KYCRegistry;
  let settlementToken: SettlementToken;
  let bond: BondToken;
  let marketplace: MarketPlace;

  let bceao: SignerWithAddress;
  let mof: SignerWithAddress;
  let commBancaire: SignerWithAddress;
  let issuingBank: SignerWithAddress;
  let buyer: SignerWithAddress;
  let seller: SignerWithAddress;
  let stranger: SignerWithAddress;

  const ISSUER_ID = ethers.keccak256(ethers.toUtf8Bytes("OAT-BJ-TEST"));
  const FACE_VALUE = 10_000n;
  const COUPON_BPS = 650n;
  const BOND_QUANTITY = 100n;

  // Prices in fXOF (6 decimals): 10,000 XOF = 10,000 * 1e6
  const INITIAL_PRICE_FXOF = 10_000n * 1_000_000n; // 10,000 XOF per bond
  const ONE_FXOF = ethers.parseUnits("1", 6);
  const MILLION_FXOF = ethers.parseUnits("1000000", 6);

  async function activateKYC(addr: string) {
    await kycRegistry.connect(commBancaire).setStatus(addr, KYCStatus.PENDING_RAVIP);
    await kycRegistry.connect(commBancaire).setStatus(addr, KYCStatus.ACTIVE);
  }

  beforeEach(async function () {
    [, bceao, mof, commBancaire, issuingBank, buyer, seller, stranger] =
      await ethers.getSigners();

    const now = BigInt(await time.latest());
    const maturityDate = now + BigInt(3 * 365 * 24 * 60 * 60);

    // Deploy contracts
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
      COUPON_BPS,
      maturityDate,
      "Test Bond",
      "TB"
    );
    await bond.waitForDeployment();

    const MPFactory = await ethers.getContractFactory("MarketPlace");
    marketplace = await MPFactory.deploy(
      await governance.getAddress(),
      await kycRegistry.getAddress(),
      await settlementToken.getAddress()
    );
    await marketplace.waitForDeployment();

    // KYC-activate participants
    await activateKYC(buyer.address);
    await activateKYC(seller.address);
    await activateKYC(mof.address);

    // Mint settlement tokens to buyer
    await settlementToken.connect(issuingBank).mint(buyer.address, MILLION_FXOF * 100n);

    // MoF issues bonds to seller
    await bond.connect(mof).issueBond(seller.address, BOND_QUANTITY);

    // Register bond on marketplace (BCEAO is a governance signer)
    await marketplace.connect(bceao).registerAsset(await bond.getAddress(), INITIAL_PRICE_FXOF);
  });

  // ---------------------------------------------------------------------------
  // Deployment
  // ---------------------------------------------------------------------------
  describe("Deployment", function () {
    it("initializes with correct addresses", async function () {
      expect(await marketplace.governance()).to.equal(await governance.getAddress());
      expect(await marketplace.kycRegistry()).to.equal(await kycRegistry.getAddress());
      expect(await marketplace.settlementToken()).to.equal(await settlementToken.getAddress());
    });

    it("registers asset with correct initial price", async function () {
      expect(await marketplace.isAssetRegistered(await bond.getAddress())).to.be.true;
      const [, refPrice] = await marketplace.getMarketState(await bond.getAddress());
      expect(refPrice).to.equal(INITIAL_PRICE_FXOF);
    });

    it("non-signer cannot register asset", async function () {
      await expect(
        marketplace.connect(stranger).registerAsset(await bond.getAddress(), INITIAL_PRICE_FXOF)
      ).to.be.revertedWith("MarketPlace: caller is not a governance signer");
    });

    it("cannot register settlement token as asset", async function () {
      await expect(
        marketplace.connect(bceao).registerAsset(await settlementToken.getAddress(), ONE_FXOF)
      ).to.be.revertedWith("MarketPlace: cannot register settlement token");
    });
  });

  // ---------------------------------------------------------------------------
  // Order Placement
  // ---------------------------------------------------------------------------
  describe("placeOrder()", function () {
    it("buyer places a buy order with sufficient fXOF allowance", async function () {
      const totalCost = BOND_QUANTITY * INITIAL_PRICE_FXOF;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);

      await expect(
        marketplace.connect(buyer).placeOrder(await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, true)
      )
        .to.emit(marketplace, "OrderPlaced")
        .withArgs(0n, buyer.address, await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, true);

      expect(await marketplace.orderCount()).to.equal(1n);
      const order = await marketplace.getOrder(0n);
      expect(order.trader).to.equal(buyer.address);
      expect(order.isBuy).to.be.true;
      expect(order.status).to.equal(0); // OPEN
    });

    it("seller places a sell order with sufficient bond allowance", async function () {
      await bond.connect(seller).approve(await marketplace.getAddress(), BOND_QUANTITY);

      await expect(
        marketplace.connect(seller).placeOrder(await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, false)
      )
        .to.emit(marketplace, "OrderPlaced")
        .withArgs(0n, seller.address, await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, false);
    });

    it("reverts buy order with insufficient fXOF allowance", async function () {
      await expect(
        marketplace.connect(buyer).placeOrder(await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, true)
      ).to.be.revertedWith("MarketPlace: insufficient fXOF allowance for buy order");
    });

    it("reverts sell order with insufficient bond allowance", async function () {
      await expect(
        marketplace.connect(seller).placeOrder(await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, false)
      ).to.be.revertedWith("MarketPlace: insufficient asset allowance for sell order");
    });

    it("reverts order from non-KYC-active participant", async function () {
      const totalCost = BOND_QUANTITY * INITIAL_PRICE_FXOF;
      await settlementToken.connect(issuingBank).mint(stranger.address, totalCost);
      await settlementToken.connect(stranger).approve(await marketplace.getAddress(), totalCost);

      await expect(
        marketplace.connect(stranger).placeOrder(await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, true)
      ).to.be.revertedWith("MarketPlace: participant not KYC-active");
    });

    it("reverts order for unregistered asset", async function () {
      const fakeToken = ethers.Wallet.createRandom().address;
      await expect(
        marketplace.connect(buyer).placeOrder(fakeToken, 10n, ONE_FXOF, true)
      ).to.be.revertedWith("MarketPlace: asset not registered");
    });

    it("reverts zero quantity order", async function () {
      await expect(
        marketplace.connect(buyer).placeOrder(await bond.getAddress(), 0n, INITIAL_PRICE_FXOF, true)
      ).to.be.revertedWith("MarketPlace: zero quantity");
    });
  });

  // ---------------------------------------------------------------------------
  // Order Cancellation
  // ---------------------------------------------------------------------------
  describe("cancelOrder()", function () {
    beforeEach(async function () {
      const totalCost = BOND_QUANTITY * INITIAL_PRICE_FXOF;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);
      await marketplace.connect(buyer).placeOrder(await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, true);
    });

    it("trader can cancel their own open order", async function () {
      await expect(marketplace.connect(buyer).cancelOrder(0n))
        .to.emit(marketplace, "OrderCancelled")
        .withArgs(0n, buyer.address);

      const order = await marketplace.getOrder(0n);
      expect(order.status).to.equal(2); // CANCELLED
    });

    it("non-trader cannot cancel someone else's order", async function () {
      await expect(marketplace.connect(stranger).cancelOrder(0n)).to.be.revertedWith(
        "MarketPlace: not authorised to cancel"
      );
    });

    it("cannot cancel an already-cancelled order", async function () {
      await marketplace.connect(buyer).cancelOrder(0n);
      await expect(marketplace.connect(buyer).cancelOrder(0n)).to.be.revertedWith(
        "MarketPlace: order is not open"
      );
    });

    it("governance can cancel any order", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);

      await expect(marketplace.connect(gcSigner).cancelOrder(0n))
        .to.emit(marketplace, "OrderCancelled")
        .withArgs(0n, gcAddress);

      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);
    });
  });

  // ---------------------------------------------------------------------------
  // DvP Order Matching
  // ---------------------------------------------------------------------------
  describe("executeMatch() — DvP atomic swap", function () {
    let buyOrderId: bigint;
    let sellOrderId: bigint;

    beforeEach(async function () {
      // Buyer: approve fXOF
      const totalCost = BOND_QUANTITY * INITIAL_PRICE_FXOF;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);

      // Seller: approve bonds
      await bond.connect(seller).approve(await marketplace.getAddress(), BOND_QUANTITY);

      // Place buy order
      let tx = await marketplace.connect(buyer).placeOrder(
        await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, true
      );
      let receipt = await tx.wait();
      buyOrderId = 0n;

      // Place sell order
      tx = await marketplace.connect(seller).placeOrder(
        await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, false
      );
      receipt = await tx.wait();
      sellOrderId = 1n;
    });

    it("executes DvP match: bonds → buyer, fXOF → seller", async function () {
      const buyerFXOFBefore = await settlementToken.balanceOf(buyer.address);
      const sellerBondsBefore = await bond.balanceOf(seller.address);

      await expect(marketplace.connect(bceao).executeMatch(buyOrderId, sellOrderId))
        .to.emit(marketplace, "OrderMatched")
        .withArgs(
          buyOrderId,
          sellOrderId,
          await bond.getAddress(),
          buyer.address,
          seller.address,
          BOND_QUANTITY,
          INITIAL_PRICE_FXOF,
          BOND_QUANTITY * INITIAL_PRICE_FXOF
        );

      // Buyer receives bonds
      expect(await bond.balanceOf(buyer.address)).to.equal(BOND_QUANTITY);

      // Seller receives fXOF
      const totalFXOF = BOND_QUANTITY * INITIAL_PRICE_FXOF;
      expect(await settlementToken.balanceOf(seller.address)).to.equal(totalFXOF);

      // Buyer's fXOF decreases
      expect(await settlementToken.balanceOf(buyer.address)).to.equal(buyerFXOFBefore - totalFXOF);

      // Both orders marked MATCHED
      expect((await marketplace.getOrder(buyOrderId)).status).to.equal(1); // MATCHED
      expect((await marketplace.getOrder(sellOrderId)).status).to.equal(1); // MATCHED
    });

    it("reverts matching non-existent order", async function () {
      await expect(marketplace.connect(bceao).executeMatch(999n, sellOrderId)).to.be.revertedWith(
        "MarketPlace: invalid order ID"
      );
    });

    it("reverts matching an order with itself", async function () {
      await expect(marketplace.connect(bceao).executeMatch(buyOrderId, buyOrderId)).to.be.revertedWith(
        "MarketPlace: cannot match order with itself"
      );
    });

    it("reverts matching wrong order types (both buy)", async function () {
      // Place another buy order
      const totalCost = BOND_QUANTITY * INITIAL_PRICE_FXOF;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);
      await marketplace.connect(buyer).placeOrder(await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, true);

      await expect(marketplace.connect(bceao).executeMatch(buyOrderId, 2n)).to.be.revertedWith(
        "MarketPlace: sellOrderId is not a sell order"
      );
    });

    it("reverts if buyer price < seller price", async function () {
      // Place sell at higher price
      await bond.connect(seller).approve(await marketplace.getAddress(), BOND_QUANTITY);
      const higherPrice = INITIAL_PRICE_FXOF * 2n;
      await marketplace.connect(seller).placeOrder(await bond.getAddress(), BOND_QUANTITY, higherPrice, false);
      const highSellOrderId = 2n;

      await expect(
        marketplace.connect(bceao).executeMatch(buyOrderId, highSellOrderId)
      ).to.be.revertedWith("MarketPlace: price mismatch");
    });

    it("reverts if quantity mismatch between buy and sell orders", async function () {
      // Place sell order with different quantity
      await bond.connect(seller).approve(await marketplace.getAddress(), BOND_QUANTITY);
      await marketplace.connect(seller).placeOrder(await bond.getAddress(), BOND_QUANTITY / 2n, INITIAL_PRICE_FXOF, false);
      const partialSellOrderId = 2n;

      await expect(
        marketplace.connect(bceao).executeMatch(buyOrderId, partialSellOrderId)
      ).to.be.revertedWith("MarketPlace: quantity mismatch");
    });

    it("reverts matching already-matched orders (double execution prevention)", async function () {
      await marketplace.connect(bceao).executeMatch(buyOrderId, sellOrderId);
      await expect(marketplace.connect(bceao).executeMatch(buyOrderId, sellOrderId)).to.be.revertedWith(
        "MarketPlace: buy order not open"
      );
    });

    it("reverts if buyer becomes non-KYC-active between order placement and match", async function () {
      await kycRegistry.connect(commBancaire).setStatus(buyer.address, KYCStatus.SUSPENDED);
      await expect(
        marketplace.connect(bceao).executeMatch(buyOrderId, sellOrderId)
      ).to.be.revertedWith("MarketPlace: buyer not KYC-active");
    });
  });

  // ---------------------------------------------------------------------------
  // Circuit Breaker — Price Deviation
  // ---------------------------------------------------------------------------
  describe("Circuit breaker — price deviation (>15%)", function () {
    it("triggers circuit breaker when trade price deviates >15% from reference", async function () {
      // Reference price: 10,000 XOF per bond
      // Trigger: trade at 12,000 XOF (20% above) — should trigger
      const deviatedPrice = INITIAL_PRICE_FXOF * 12n / 10n; // 12,000 XOF = 20% above

      const totalCost = BOND_QUANTITY * deviatedPrice;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);
      await marketplace.connect(buyer).placeOrder(await bond.getAddress(), BOND_QUANTITY, deviatedPrice, true);

      await bond.connect(seller).approve(await marketplace.getAddress(), BOND_QUANTITY);
      await marketplace.connect(seller).placeOrder(await bond.getAddress(), BOND_QUANTITY, deviatedPrice, false);

      await expect(marketplace.connect(bceao).executeMatch(0n, 1n))
        .to.emit(marketplace, "CircuitBreakerTriggered")
        .withArgs(
          await bond.getAddress(),
          "PRICE_DEVIATION_EXCEEDED",
          INITIAL_PRICE_FXOF,
          deviatedPrice,
          await ethers.provider.getBlock("latest").then(b => b!.timestamp + 1)
        );

      expect(await marketplace.isCircuitBreakerActive(await bond.getAddress())).to.be.true;
    });

    it("does NOT trigger circuit breaker at exactly 15% deviation", async function () {
      // 15% above: 10,000 * 1.15 = 11,500 XOF — exactly at threshold, should NOT trigger (> not >=)
      const exactThresholdPrice = INITIAL_PRICE_FXOF * 115n / 100n; // 11,500

      const totalCost = BOND_QUANTITY * exactThresholdPrice;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);
      await marketplace.connect(buyer).placeOrder(await bond.getAddress(), BOND_QUANTITY, exactThresholdPrice, true);

      await bond.connect(seller).approve(await marketplace.getAddress(), BOND_QUANTITY);
      await marketplace.connect(seller).placeOrder(await bond.getAddress(), BOND_QUANTITY, exactThresholdPrice, false);

      await marketplace.connect(bceao).executeMatch(0n, 1n);

      expect(await marketplace.isCircuitBreakerActive(await bond.getAddress())).to.be.false;
    });

    it("wouldTriggerPriceBreaker correctly identifies triggering prices", async function () {
      const triggeringPrice = INITIAL_PRICE_FXOF * 12n / 10n; // 20% above
      const [wouldTrigger, deviationBps] = await marketplace.wouldTriggerPriceBreaker(
        await bond.getAddress(),
        triggeringPrice
      );
      expect(wouldTrigger).to.be.true;
      expect(deviationBps).to.equal(2000n); // 20%
    });

    it("new orders are blocked when circuit breaker is active", async function () {
      // Trigger the circuit breaker
      const deviatedPrice = INITIAL_PRICE_FXOF * 12n / 10n;
      const totalCost = BOND_QUANTITY * deviatedPrice;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);
      await marketplace.connect(buyer).placeOrder(await bond.getAddress(), BOND_QUANTITY, deviatedPrice, true);
      await bond.connect(seller).approve(await marketplace.getAddress(), BOND_QUANTITY);
      await marketplace.connect(seller).placeOrder(await bond.getAddress(), BOND_QUANTITY, deviatedPrice, false);
      await marketplace.connect(bceao).executeMatch(0n, 1n);

      // Try placing new order — should fail
      await expect(
        marketplace.connect(buyer).placeOrder(await bond.getAddress(), 1n, INITIAL_PRICE_FXOF, true)
      ).to.be.revertedWith("MarketPlace: circuit breaker active for this asset");
    });
  });

  // ---------------------------------------------------------------------------
  // Circuit Breaker — Net Sell Pressure
  // ---------------------------------------------------------------------------
  describe("Circuit breaker — net sell pressure (>30% of supply)", function () {
    it("triggers circuit breaker when cumulative sell volume > 30% of supply in 24h", async function () {
      // Bond supply: 100 tokens
      // 30% threshold: 30 tokens
      // We need to sell >30 tokens in a 24h window
      // Issue more bonds to seller so they can sell 31
      await bond.connect(mof).issueBond(seller.address, 50n); // seller now has 150 bonds

      // Place and execute a trade of 31 bonds (>30% of 100 supply)
      const tradeQty = 31n;
      const totalCost = tradeQty * INITIAL_PRICE_FXOF;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);
      await marketplace.connect(buyer).placeOrder(await bond.getAddress(), tradeQty, INITIAL_PRICE_FXOF, true);
      await bond.connect(seller).approve(await marketplace.getAddress(), tradeQty);
      await marketplace.connect(seller).placeOrder(await bond.getAddress(), tradeQty, INITIAL_PRICE_FXOF, false);

      // Execute — net sell of 31/150 total supply = 20.6%... but total supply grows.
      // Let's check: total supply after issueBond = 100 + 50 = 150. 31/150 = 20.6% < 30%.
      // To properly trigger: 30% of 150 = 45. Need >45 bonds sold.

      // Cancel those orders and redo with >45
      await marketplace.connect(buyer).cancelOrder(0n);
      await marketplace.connect(seller).cancelOrder(1n);

      const tradeQty2 = 46n; // 46/150 = 30.67% > 30%
      const totalCost2 = tradeQty2 * INITIAL_PRICE_FXOF;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost2);
      await marketplace.connect(buyer).placeOrder(await bond.getAddress(), tradeQty2, INITIAL_PRICE_FXOF, true);
      await bond.connect(seller).approve(await marketplace.getAddress(), tradeQty2);
      await marketplace.connect(seller).placeOrder(await bond.getAddress(), tradeQty2, INITIAL_PRICE_FXOF, false);

      await expect(marketplace.connect(bceao).executeMatch(2n, 3n))
        .to.emit(marketplace, "CircuitBreakerTriggered")
        .withArgs(
          await bond.getAddress(),
          "NET_SELL_PRESSURE_EXCEEDED",
          INITIAL_PRICE_FXOF,
          INITIAL_PRICE_FXOF,
          await ethers.provider.getBlock("latest").then(b => b!.timestamp + 1)
        );

      expect(await marketplace.isCircuitBreakerActive(await bond.getAddress())).to.be.true;
    });
  });

  // ---------------------------------------------------------------------------
  // Circuit Breaker Reset (Governance)
  // ---------------------------------------------------------------------------
  describe("resetCircuitBreaker()", function () {
    beforeEach(async function () {
      // Trigger circuit breaker
      const deviatedPrice = INITIAL_PRICE_FXOF * 12n / 10n;
      const totalCost = BOND_QUANTITY * deviatedPrice;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);
      await marketplace.connect(buyer).placeOrder(await bond.getAddress(), BOND_QUANTITY, deviatedPrice, true);
      await bond.connect(seller).approve(await marketplace.getAddress(), BOND_QUANTITY);
      await marketplace.connect(seller).placeOrder(await bond.getAddress(), BOND_QUANTITY, deviatedPrice, false);
      await marketplace.connect(bceao).executeMatch(0n, 1n);
    });

    it("governance can reset circuit breaker", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);

      await expect(marketplace.connect(gcSigner).resetCircuitBreaker(await bond.getAddress()))
        .to.emit(marketplace, "CircuitBreakerReset")
        .withArgs(await bond.getAddress(), gcAddress);

      expect(await marketplace.isCircuitBreakerActive(await bond.getAddress())).to.be.false;

      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);
    });

    it("non-governance cannot reset circuit breaker", async function () {
      await expect(
        marketplace.connect(stranger).resetCircuitBreaker(await bond.getAddress())
      ).to.be.revertedWith("MarketPlace: caller is not GovernanceController");
    });
  });

  // ---------------------------------------------------------------------------
  // Global Pause
  // ---------------------------------------------------------------------------
  describe("Global pause (governance)", function () {
    it("governance can set global pause, blocking all orders", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);

      await expect(marketplace.connect(gcSigner).setGlobalPause(true))
        .to.emit(marketplace, "GlobalPauseSet")
        .withArgs(true, gcAddress);

      const totalCost = BOND_QUANTITY * INITIAL_PRICE_FXOF;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);
      await expect(
        marketplace.connect(buyer).placeOrder(await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, true)
      ).to.be.revertedWith("MarketPlace: marketplace globally paused");

      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);
    });

    it("governance can lift global pause", async function () {
      const gcAddress = await governance.getAddress();
      await ethers.provider.send("hardhat_impersonateAccount", [gcAddress]);
      await ethers.provider.send("hardhat_setBalance", [gcAddress, "0x1000000000000000000"]);
      const gcSigner = await ethers.getSigner(gcAddress);

      await marketplace.connect(gcSigner).setGlobalPause(true);
      await marketplace.connect(gcSigner).setGlobalPause(false);
      expect(await marketplace.globalPaused()).to.be.false;

      await ethers.provider.send("hardhat_stopImpersonatingAccount", [gcAddress]);
    });
  });

  // ---------------------------------------------------------------------------
  // Platform-level Pause via GovernanceController
  // ---------------------------------------------------------------------------
  describe("Platform pause via GovernanceController", function () {
    it("GovernanceController pause blocks marketplace operations", async function () {
      const marketplaceAddress = await marketplace.getAddress();
      await governance.connect(bceao).pause(marketplaceAddress);
      await governance.connect(mof).approveProposal(0);

      const totalCost = BOND_QUANTITY * INITIAL_PRICE_FXOF;
      await settlementToken.connect(buyer).approve(await marketplace.getAddress(), totalCost);
      await expect(
        marketplace.connect(buyer).placeOrder(await bond.getAddress(), BOND_QUANTITY, INITIAL_PRICE_FXOF, true)
      ).to.be.revertedWith("MarketPlace: marketplace is paused");
    });
  });
});

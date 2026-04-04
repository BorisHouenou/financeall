import { ethers } from "hardhat";

/**
 * Financeall Platform — Deployment Script
 *
 * Deployment order (dependency graph):
 *   1. GovernanceController  (no dependencies)
 *   2. KYCRegistry           (depends on: GovernanceController)
 *   3. SettlementToken       (depends on: GovernanceController, KYCRegistry)
 *   4. BondToken             (depends on: GovernanceController, KYCRegistry, SettlementToken)
 *   5. PropertySPV           (depends on: GovernanceController, KYCRegistry, SettlementToken)
 *   6. MarketPlace           (depends on: GovernanceController, KYCRegistry, SettlementToken)
 *
 * On Hyperledger Besu IBFT 2.0, gas price is 0. The signers below should be
 * replaced with actual regulatory key holder addresses before mainnet deployment.
 */

async function main(): Promise<void> {
  const [deployer, bceao, mof, commBancaire, issuingBank, operator, investor1, investor2] =
    await ethers.getSigners();

  console.log("=================================================================");
  console.log("  Financeall — Benin Tokenized Finance Platform");
  console.log("  Deployment to Hyperledger Besu IBFT 2.0");
  console.log("=================================================================");
  console.log(`\nDeployer:          ${deployer.address}`);
  console.log(`BCEAO:             ${bceao.address}`);
  console.log(`Ministry of Finance: ${mof.address}`);
  console.log(`Commission Bancaire: ${commBancaire.address}`);
  console.log(`Issuing Bank:      ${issuingBank.address}`);
  console.log(`Operator:          ${operator.address}`);

  // -------------------------------------------------------------------------
  // 1. GovernanceController
  // -------------------------------------------------------------------------
  console.log("\n[1/6] Deploying GovernanceController...");
  const GovernanceControllerFactory = await ethers.getContractFactory("GovernanceController");
  const governance = await GovernanceControllerFactory.deploy(
    bceao.address,
    mof.address,
    commBancaire.address
  );
  await governance.waitForDeployment();
  const governanceAddress = await governance.getAddress();
  console.log(`      GovernanceController deployed at: ${governanceAddress}`);

  // -------------------------------------------------------------------------
  // 2. KYCRegistry
  // -------------------------------------------------------------------------
  console.log("\n[2/6] Deploying KYCRegistry...");
  const KYCRegistryFactory = await ethers.getContractFactory("KYCRegistry");
  const kycRegistry = await KYCRegistryFactory.deploy(governanceAddress);
  await kycRegistry.waitForDeployment();
  const kycRegistryAddress = await kycRegistry.getAddress();
  console.log(`      KYCRegistry deployed at:          ${kycRegistryAddress}`);

  // -------------------------------------------------------------------------
  // 3. SettlementToken
  // -------------------------------------------------------------------------
  console.log("\n[3/6] Deploying SettlementToken (fXOF)...");
  const SettlementTokenFactory = await ethers.getContractFactory("SettlementToken");
  const settlementToken = await SettlementTokenFactory.deploy(
    governanceAddress,
    kycRegistryAddress,
    issuingBank.address
  );
  await settlementToken.waitForDeployment();
  const settlementTokenAddress = await settlementToken.getAddress();
  console.log(`      SettlementToken (fXOF) deployed at: ${settlementTokenAddress}`);

  // -------------------------------------------------------------------------
  // 4. BondToken — Benin OAT 2028
  // -------------------------------------------------------------------------
  console.log("\n[4/6] Deploying BondToken (OAT-BJ-2028)...");

  const issuerId = ethers.keccak256(ethers.toUtf8Bytes("OAT-BJ-2028-Q1"));
  const faceValue = 10_000n; // 10,000 XOF per bond unit
  const couponRateBps = 650n; // 6.50% annual coupon
  const maturityDate = BigInt(Math.floor(Date.now() / 1000) + 365 * 24 * 60 * 60 * 3); // ~3 years from now

  const BondTokenFactory = await ethers.getContractFactory("BondToken");
  const bondToken = await BondTokenFactory.deploy(
    governanceAddress,
    kycRegistryAddress,
    settlementTokenAddress,
    issuerId,
    faceValue,
    couponRateBps,
    maturityDate,
    "Benin OAT 2028 Q1",
    "OAT-BJ-28Q1"
  );
  await bondToken.waitForDeployment();
  const bondTokenAddress = await bondToken.getAddress();
  console.log(`      BondToken deployed at:            ${bondTokenAddress}`);
  console.log(`        Face value: ${faceValue} XOF | Coupon: ${couponRateBps} bps | Maturity: ${new Date(Number(maturityDate) * 1000).toISOString().split('T')[0]}`);

  // -------------------------------------------------------------------------
  // 5. PropertySPV — Cotonou Office Tower A
  // -------------------------------------------------------------------------
  console.log("\n[5/6] Deploying PropertySPV (Cotonou Office Tower A)...");

  const propertyId = ethers.keccak256(ethers.toUtf8Bytes("ANC-BJ-COT-2024-00142"));
  const propertyValueXOF = 500_000_000n; // 500 million XOF
  const totalPropertyShares = 10_000n;    // 10,000 fractional shares
  // All shares initially to deployer; investors receive via secondary trading
  const initialHolders = [deployer.address];
  const initialShares = [totalPropertyShares];

  const PropertySPVFactory = await ethers.getContractFactory("PropertySPV");
  const propertySPV = await PropertySPVFactory.deploy(
    governanceAddress,
    kycRegistryAddress,
    settlementTokenAddress,
    propertyId,
    propertyValueXOF,
    operator.address,
    initialHolders,
    initialShares,
    "Cotonou Office Tower A",
    "SPV-COT-A"
  );
  await propertySPV.waitForDeployment();
  const propertySPVAddress = await propertySPV.getAddress();
  console.log(`      PropertySPV deployed at:          ${propertySPVAddress}`);
  console.log(`        Property value: ${propertyValueXOF.toLocaleString()} XOF | Shares: ${totalPropertyShares}`);

  // -------------------------------------------------------------------------
  // 6. MarketPlace
  // -------------------------------------------------------------------------
  console.log("\n[6/6] Deploying MarketPlace...");
  const MarketPlaceFactory = await ethers.getContractFactory("MarketPlace");
  const marketPlace = await MarketPlaceFactory.deploy(
    governanceAddress,
    kycRegistryAddress,
    settlementTokenAddress
  );
  await marketPlace.waitForDeployment();
  const marketPlaceAddress = await marketPlace.getAddress();
  console.log(`      MarketPlace deployed at:          ${marketPlaceAddress}`);

  // -------------------------------------------------------------------------
  // Post-deployment: Register assets on MarketPlace
  // -------------------------------------------------------------------------
  console.log("\n[Post-deploy] Registering assets on MarketPlace...");

  // Initial reference prices in fXOF (6 decimals)
  // Bond: 10,000 XOF = 10,000 * 1e6 fXOF
  const bondInitialPrice = 10_000n * 1_000_000n;
  // SPV share: 500M XOF / 10,000 shares = 50,000 XOF per share = 50,000 * 1e6 fXOF
  const spvInitialPrice = 50_000n * 1_000_000n;

  // Note: registerAsset requires a governance signer. On testnet, bceao calls this.
  const marketPlaceAsBCEAO = marketPlace.connect(bceao);
  await (marketPlaceAsBCEAO as any).registerAsset(bondTokenAddress, bondInitialPrice);
  console.log(`      BondToken registered on MarketPlace (price: ${bondInitialPrice} fXOF)`);

  await (marketPlaceAsBCEAO as any).registerAsset(propertySPVAddress, spvInitialPrice);
  console.log(`      PropertySPV registered on MarketPlace (price: ${spvInitialPrice} fXOF)`);

  // -------------------------------------------------------------------------
  // Deployment Summary
  // -------------------------------------------------------------------------
  console.log("\n=================================================================");
  console.log("  DEPLOYMENT COMPLETE — Contract Addresses");
  console.log("=================================================================");
  console.log(`GovernanceController : ${governanceAddress}`);
  console.log(`KYCRegistry          : ${kycRegistryAddress}`);
  console.log(`SettlementToken(fXOF): ${settlementTokenAddress}`);
  console.log(`BondToken            : ${bondTokenAddress}`);
  console.log(`PropertySPV          : ${propertySPVAddress}`);
  console.log(`MarketPlace          : ${marketPlaceAddress}`);
  console.log("=================================================================\n");

  // Output as JSON for CI/CD pipeline consumption
  const deploymentManifest = {
    network: (await ethers.provider.getNetwork()).name,
    chainId: (await ethers.provider.getNetwork()).chainId.toString(),
    deployedAt: new Date().toISOString(),
    contracts: {
      GovernanceController: governanceAddress,
      KYCRegistry: kycRegistryAddress,
      SettlementToken: settlementTokenAddress,
      BondToken: bondTokenAddress,
      PropertySPV: propertySPVAddress,
      MarketPlace: marketPlaceAddress,
    },
    signers: {
      BCEAO: bceao.address,
      MoF: mof.address,
      CommBancaire: commBancaire.address,
      IssuingBank: issuingBank.address,
      Operator: operator.address,
    },
  };

  console.log("Deployment manifest (JSON):");
  console.log(JSON.stringify(deploymentManifest, null, 2));
}

main()
  .then(() => process.exit(0))
  .catch((error: Error) => {
    console.error("Deployment failed:", error);
    process.exit(1);
  });

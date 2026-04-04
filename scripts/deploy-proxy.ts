/**
 * Deploy SettlementTokenV2 behind a UUPS proxy.
 *
 * Usage:
 *   npx hardhat run scripts/deploy-proxy.ts --network besu-local
 *
 * This deploys:
 *   1. SettlementTokenV2 implementation contract
 *   2. ERC1967Proxy pointing to the implementation
 *   3. Initializes via initialize()
 *
 * After deployment, the proxy address is the new fXOF token address.
 * The existing non-upgradeable SettlementToken can be migrated by:
 *   1. Freezing all accounts in old contract (governance action)
 *   2. Minting equivalent balances in proxy contract (issuing bank)
 *   3. Updating SETTLEMENT_TOKEN_ADDRESS in all backend configs
 */

import { ethers, upgrades } from "hardhat";

async function main() {
  const [deployer] = await ethers.getSigners();

  // These must already be deployed (from scripts/deploy.ts)
  const GOVERNANCE = process.env.GOVERNANCE_ADDRESS ?? "";
  const KYC_REGISTRY = process.env.KYC_REGISTRY_ADDRESS ?? "";
  const ISSUING_BANK = process.env.ISSUING_BANK_ADDRESS ?? deployer.address;

  if (!GOVERNANCE || !KYC_REGISTRY) {
    throw new Error(
      "Set GOVERNANCE_ADDRESS and KYC_REGISTRY_ADDRESS env vars before running this script"
    );
  }

  console.log("Deploying SettlementTokenV2 (UUPS upgradeable) ...");
  console.log("  Deployer:    ", deployer.address);
  console.log("  Governance:  ", GOVERNANCE);
  console.log("  KYC Registry:", KYC_REGISTRY);
  console.log("  Issuing Bank:", ISSUING_BANK);

  const SettlementTokenV2 = await ethers.getContractFactory("SettlementTokenV2");

  const proxy = await upgrades.deployProxy(
    SettlementTokenV2,
    [GOVERNANCE, KYC_REGISTRY, ISSUING_BANK],
    {
      kind: "uups",
      initializer: "initialize",
    }
  );

  await proxy.waitForDeployment();
  const proxyAddress = await proxy.getAddress();
  const implAddress = await upgrades.erc1967.getImplementationAddress(proxyAddress);

  console.log("\n=== SettlementTokenV2 Deployment Complete ===");
  console.log("  Proxy address:          ", proxyAddress);
  console.log("  Implementation address: ", implAddress);
  console.log("\nUpdate SETTLEMENT_TOKEN_ADDRESS in:");
  console.log("  - backend/.env");
  console.log("  - infra/k8s/secrets.yaml");
  console.log("  - hardhat.config.ts (for test fixtures)");
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

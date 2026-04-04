import { HardhatUserConfig } from "hardhat/config";
import "@nomicfoundation/hardhat-toolbox";
import "@openzeppelin/hardhat-upgrades";

const config: HardhatUserConfig = {
  solidity: {
    version: "0.8.24",
    settings: {
      optimizer: {
        enabled: true,
        runs: 200,
      },
      evmVersion: "london", // Compatible with Hyperledger Besu IBFT 2.0
    },
  },
  networks: {
    // Local Hardhat network — used for testing
    hardhat: {
      chainId: 1337,
      accounts: {
        count: 20,
        accountsBalance: "10000000000000000000000", // 10,000 ETH each (for gas on permissioned chain)
      },
    },
    // Hyperledger Besu local node
    besu_local: {
      url: "http://localhost:8545",
      chainId: 1337,
      // Accounts are managed by Besu node key management in production.
      // For local dev, supply private keys via environment variables.
      accounts: process.env.DEPLOYER_PRIVATE_KEY
        ? [process.env.DEPLOYER_PRIVATE_KEY]
        : [],
      gas: "auto",
      gasPrice: 0, // Permissioned network: zero gas price
    },
    // Hyperledger Besu testnet (BCEAO sandbox)
    besu_testnet: {
      url: process.env.BESU_TESTNET_RPC_URL || "http://testnet.financeall.bj:8545",
      chainId: Number(process.env.BESU_TESTNET_CHAIN_ID || "138"),
      accounts: process.env.DEPLOYER_PRIVATE_KEY
        ? [process.env.DEPLOYER_PRIVATE_KEY]
        : [],
      gas: "auto",
      gasPrice: 0,
    },
  },
  paths: {
    sources: "./contracts",
    tests: "./test",
    cache: "./cache",
    artifacts: "./artifacts",
  },
  typechain: {
    outDir: "typechain-types",
    target: "ethers-v6",
  },
  gasReporter: {
    enabled: process.env.REPORT_GAS === "true",
    currency: "XOF",
  },
};

export default config;

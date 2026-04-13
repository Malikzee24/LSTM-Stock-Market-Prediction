"""
test_blockchain.py — Unit tests for PyChain.

Tests cover:
  - Block creation and hash computation
  - Genesis block properties
  - Proof of Work correctness
  - Transaction validation (happy path and edge cases)
  - Balance calculation
  - Chain integrity validation (tamper detection)
  - Wallet key generation, signing, and verification
  - Chain persistence (save / load round-trip)
"""

import os
import sys
import json
import unittest
import tempfile

# Allow running tests from the project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from blockchain.block      import Block
from blockchain.blockchain import Blockchain, MINING_DIFFICULTY, MINING_REWARD
from wallet.wallet         import Wallet


# ──────────────────────────────────────────────────────────────────────────────
# BLOCK TESTS
# ──────────────────────────────────────────────────────────────────────────────

class TestBlock(unittest.TestCase):
    """Unit tests for the Block class."""

    def setUp(self):
        """Create a sample block used across multiple tests."""
        self.block = Block(
            index         = 1,
            transactions  = [{"sender": "alice", "recipient": "bob", "amount": 5.0}],
            previous_hash = "0" * 64,
        )

    def test_hash_is_64_hex_chars(self):
        """SHA-256 hashes must be exactly 64 hexadecimal characters."""
        self.assertEqual(len(self.block.hash), 64)
        int(self.block.hash, 16)   # Raises ValueError if not valid hex

    def test_hash_changes_when_data_changes(self):
        """Changing any field must produce a completely different hash (avalanche effect)."""
        original_hash = self.block.compute_hash()
        self.block.nonce += 1
        new_hash = self.block.compute_hash()
        self.assertNotEqual(original_hash, new_hash)

    def test_to_dict_contains_all_fields(self):
        """to_dict() must include every field needed for serialisation."""
        d = self.block.to_dict()
        for key in ("index", "timestamp", "transactions", "previous_hash", "nonce", "hash"):
            self.assertIn(key, d)

    def test_repr_is_informative(self):
        """__repr__ should contain the block index."""
        self.assertIn("1", repr(self.block))


# ──────────────────────────────────────────────────────────────────────────────
# BLOCKCHAIN TESTS
# ──────────────────────────────────────────────────────────────────────────────

class TestBlockchain(unittest.TestCase):
    """Unit tests for the Blockchain class."""

    def setUp(self):
        """Create a fresh blockchain backed by a temporary file for each test."""
        self.tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self.tmp.close()
        os.unlink(self.tmp.name)         # Remove the file so BC creates genesis fresh
        self.bc = Blockchain(chain_file=self.tmp.name)

        # Create two wallets and seed Alice via a direct balance manipulation
        self.alice = Wallet()
        self.bob   = Wallet()

        # Give Alice some coins by faking a coinbase transaction in the genesis block
        # (In a real test harness, we'd mine a reward block first.)
        self._seed_wallet(self.alice.address, 100.0)

    def _seed_wallet(self, address: str, amount: float):
        """Helper: add a coinbase transaction and mine a block to fund a wallet."""
        self.bc.add_transaction("NETWORK", address, amount, fee=0.0, note="seed")
        self.bc.mine_pending_transactions(miner_address="NETWORK")

    def tearDown(self):
        """Remove the temporary chain file after each test."""
        if os.path.exists(self.tmp.name):
            os.unlink(self.tmp.name)

    # ── Genesis block ──────────────────────────────────────────────────────────

    def test_genesis_block_is_index_zero(self):
        self.assertEqual(self.bc.chain[0].index, 0)

    def test_genesis_block_has_no_transactions(self):
        self.assertEqual(len(self.bc.chain[0].transactions), 0)

    def test_genesis_previous_hash_is_zeros(self):
        self.assertTrue(self.bc.chain[0].previous_hash.startswith("0"))

    # ── Proof of Work ─────────────────────────────────────────────────────────

    def test_mined_block_hash_starts_with_zeros(self):
        """Every mined block must satisfy the difficulty target."""
        for block in self.bc.chain[1:]:
            self.assertTrue(
                block.hash.startswith("0" * MINING_DIFFICULTY),
                f"Block #{block.index} hash doesn't satisfy difficulty: {block.hash}"
            )

    # ── Transactions ──────────────────────────────────────────────────────────

    def test_valid_transaction_added_to_mempool(self):
        count_before = len(self.bc.pending_transactions)
        self.bc.add_transaction(self.alice.address, self.bob.address, 10.0)
        self.assertEqual(len(self.bc.pending_transactions), count_before + 1)

    def test_transaction_with_insufficient_funds_raises(self):
        with self.assertRaises(ValueError):
            self.bc.add_transaction(self.bob.address, self.alice.address, 9999.0)

    def test_negative_amount_raises(self):
        with self.assertRaises(ValueError):
            self.bc.add_transaction(self.alice.address, self.bob.address, -1.0)

    def test_zero_amount_raises(self):
        with self.assertRaises(ValueError):
            self.bc.add_transaction(self.alice.address, self.bob.address, 0.0)

    def test_empty_sender_raises(self):
        with self.assertRaises(ValueError):
            self.bc.add_transaction("", self.bob.address, 5.0)

    def test_empty_recipient_raises(self):
        with self.assertRaises(ValueError):
            self.bc.add_transaction(self.alice.address, "", 5.0)

    def test_negative_fee_raises(self):
        with self.assertRaises(ValueError):
            self.bc.add_transaction(self.alice.address, self.bob.address, 5.0, fee=-1.0)

    # ── Mining ────────────────────────────────────────────────────────────────

    def test_mine_returns_none_when_mempool_empty(self):
        self.bc.pending_transactions = []
        result = self.bc.mine_pending_transactions("miner")
        self.assertIsNone(result)

    def test_mine_clears_mempool(self):
        self.bc.add_transaction(self.alice.address, self.bob.address, 5.0)
        self.bc.mine_pending_transactions("miner")
        self.assertEqual(len(self.bc.pending_transactions), 0)

    def test_mine_increases_chain_length(self):
        length_before = self.bc.length
        self.bc.add_transaction(self.alice.address, self.bob.address, 5.0)
        self.bc.mine_pending_transactions("miner")
        self.assertEqual(self.bc.length, length_before + 1)

    def test_miner_receives_reward(self):
        miner = Wallet()
        self.bc.add_transaction(self.alice.address, self.bob.address, 5.0)
        self.bc.mine_pending_transactions(miner.address)
        self.assertAlmostEqual(self.bc.get_balance(miner.address), MINING_REWARD)

    # ── Balances ──────────────────────────────────────────────────────────────

    def test_sender_balance_decreases_after_transaction(self):
        alice_balance_before = self.bc.get_balance(self.alice.address)
        amount = 10.0
        self.bc.add_transaction(self.alice.address, self.bob.address, amount)
        self.bc.mine_pending_transactions("miner")
        alice_balance_after = self.bc.get_balance(self.alice.address)
        self.assertAlmostEqual(alice_balance_after, alice_balance_before - amount)

    def test_recipient_balance_increases_after_transaction(self):
        bob_balance_before = self.bc.get_balance(self.bob.address)
        amount = 10.0
        self.bc.add_transaction(self.alice.address, self.bob.address, amount)
        self.bc.mine_pending_transactions("miner")
        bob_balance_after = self.bc.get_balance(self.bob.address)
        self.assertAlmostEqual(bob_balance_after, bob_balance_before + amount)

    def test_unknown_address_balance_is_zero(self):
        self.assertEqual(self.bc.get_balance("does_not_exist_" + "x" * 30), 0.0)

    # ── Chain Validation ──────────────────────────────────────────────────────

    def test_valid_chain_passes_validation(self):
        self.assertTrue(self.bc.is_chain_valid())

    def test_tampered_transaction_fails_validation(self):
        """Altering a transaction in a mined block must invalidate the chain."""
        self.bc.add_transaction(self.alice.address, self.bob.address, 10.0)
        self.bc.mine_pending_transactions("miner")

        # Tamper with a transaction amount in the last mined block
        self.bc.last_block.transactions[0]["amount"] = 99999.0
        self.assertFalse(self.bc.is_chain_valid())

    def test_tampered_hash_fails_validation(self):
        """Directly overwriting a stored hash must invalidate the chain."""
        self.bc.add_transaction(self.alice.address, self.bob.address, 10.0)
        self.bc.mine_pending_transactions("miner")
        self.bc.last_block.hash = "0" * 64   # Force a bogus hash
        self.assertFalse(self.bc.is_chain_valid())

    # ── Persistence ───────────────────────────────────────────────────────────

    def test_save_and_reload_chain(self):
        """Chain saved to disk must be fully reconstructable."""
        self.bc.add_transaction(self.alice.address, self.bob.address, 10.0)
        self.bc.mine_pending_transactions("miner")
        length_before = self.bc.length

        # Reload from the same file
        bc2 = Blockchain(chain_file=self.tmp.name)
        self.assertEqual(bc2.length, length_before)
        self.assertEqual(bc2.last_block.hash, self.bc.last_block.hash)

    # ── Transaction History ───────────────────────────────────────────────────

    def test_transaction_history_not_empty_after_mining(self):
        self.bc.add_transaction(self.alice.address, self.bob.address, 10.0)
        self.bc.mine_pending_transactions("miner")
        history = self.bc.get_transaction_history(self.alice.address)
        self.assertGreater(len(history), 0)

    def test_transaction_history_empty_for_unknown_address(self):
        history = self.bc.get_transaction_history("nobody_" + "0" * 33)
        self.assertEqual(history, [])


# ──────────────────────────────────────────────────────────────────────────────
# WALLET TESTS
# ──────────────────────────────────────────────────────────────────────────────

class TestWallet(unittest.TestCase):
    """Unit tests for the Wallet class."""

    def setUp(self):
        self.wallet = Wallet()
        self.sample_tx = {
            "sender"   : self.wallet.address,
            "recipient": "bob_address",
            "amount"   : 10.0,
            "fee"      : 0.1,
            "note"     : "test payment",
        }

    def test_address_is_40_hex_chars(self):
        self.assertEqual(len(self.wallet.address), 40)
        int(self.wallet.address, 16)   # Raises if not valid hex

    def test_two_wallets_have_different_addresses(self):
        wallet2 = Wallet()
        self.assertNotEqual(self.wallet.address, wallet2.address)

    def test_sign_returns_bytes(self):
        sig = self.wallet.sign_transaction(self.sample_tx)
        self.assertIsInstance(sig, bytes)
        self.assertGreater(len(sig), 0)

    def test_valid_signature_verifies(self):
        sig = self.wallet.sign_transaction(self.sample_tx)
        pub_pem = self.wallet.get_public_key_pem()
        self.assertTrue(Wallet.verify_signature(pub_pem, self.sample_tx, sig))

    def test_tampered_transaction_fails_verification(self):
        sig = self.wallet.sign_transaction(self.sample_tx)
        tampered = {**self.sample_tx, "amount": 9999.0}   # Changed amount
        pub_pem = self.wallet.get_public_key_pem()
        self.assertFalse(Wallet.verify_signature(pub_pem, tampered, sig))

    def test_wrong_public_key_fails_verification(self):
        sig = self.wallet.sign_transaction(self.sample_tx)
        other_wallet = Wallet()
        other_pub_pem = other_wallet.get_public_key_pem()
        self.assertFalse(Wallet.verify_signature(other_pub_pem, self.sample_tx, sig))

    def test_save_and_load_wallet(self):
        """Wallet saved to disk and reloaded must have the same address."""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            filepath = f.name
        try:
            self.wallet.save_to_file(filepath)
            loaded = Wallet.load_from_file(filepath)
            self.assertEqual(loaded.address, self.wallet.address)
        finally:
            os.unlink(filepath)

    def test_pem_keys_are_strings(self):
        self.assertIsInstance(self.wallet.get_public_key_pem(), str)
        self.assertIsInstance(self.wallet.get_private_key_pem(), str)

    def test_public_key_pem_contains_header(self):
        self.assertIn("BEGIN PUBLIC KEY", self.wallet.get_public_key_pem())

    def test_private_key_pem_contains_header(self):
        self.assertIn("BEGIN PRIVATE KEY", self.wallet.get_private_key_pem())


# ──────────────────────────────────────────────────────────────────────────────
# RUN
# ──────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    unittest.main(verbosity=2)

"""
blockchain.py — The Blockchain class: chain management, mining, and validation.

Responsibilities:
  - Maintain an ordered list of Block objects (the chain)
  - Manage a mempool (pending transactions not yet mined)
  - Mine new blocks using Proof of Work (PoW)
  - Validate the integrity of the entire chain
  - Persist the chain to / load it from a JSON file
  - Maintain account balances derived from confirmed transactions
"""

import json
import os
from .block import Block


# ──────────────────────────────────────────────────────────────────────────────
# CONSTANTS
# ──────────────────────────────────────────────────────────────────────────────

MINING_DIFFICULTY  = 4          # Hash must start with this many zeros (e.g., "0000...")
MINING_REWARD      = 10.0       # Coins awarded to the miner for each successfully mined block
GENESIS_PREV_HASH  = "0" * 64   # Placeholder previous-hash for the very first block


class Blockchain:
    """
    The Blockchain is a linked list of Block objects, secured by cryptographic
    hashes and governed by a Proof of Work consensus mechanism.

    Key properties:
      - Immutability : altering any block invalidates every subsequent block's hash.
      - Transparency : every transaction is visible to anyone who has the chain.
      - Decentralised: in a real network, many nodes each hold a copy.

    Here we model a single-node (local) blockchain for educational purposes.
    """

    def __init__(self, chain_file: str = "chain.json"):
        """
        Initialise the blockchain.

        Args:
            chain_file: Path where the chain is persisted between sessions.
                        Defaults to 'chain.json' in the working directory.
        """
        self.chain_file           = chain_file
        self.pending_transactions : list = []   # Mempool: confirmed but not yet mined txns
        self.chain                : list = []   # Ordered list of Block objects

        # Try to load an existing chain from disk; otherwise create genesis block
        if os.path.exists(chain_file):
            self._load_chain()
        else:
            self._create_genesis_block()

    # ──────────────────────────────────────────────────────────────────────────
    # GENESIS BLOCK
    # ──────────────────────────────────────────────────────────────────────────

    def _create_genesis_block(self):
        """
        Create and append the Genesis Block — the very first block (index 0).

        The genesis block has no real predecessor, so we use a string of 64
        zeros as its previous_hash.  It contains no transactions and is
        hardcoded rather than mined.
        """
        genesis = Block(
            index         = 0,
            transactions  = [],
            previous_hash = GENESIS_PREV_HASH,
        )
        self.chain.append(genesis)
        self.save_chain()   # Persist immediately so we have a starting file

    # ──────────────────────────────────────────────────────────────────────────
    # PROOF OF WORK (MINING)
    # ──────────────────────────────────────────────────────────────────────────

    def proof_of_work(self, block: Block) -> str:
        """
        Find a nonce that makes block.hash start with MINING_DIFFICULTY zeros.

        This is computationally expensive by design — miners must invest real
        CPU time to 'earn' the right to add a block.  The difficulty is easily
        verified by anyone in O(1) by checking the hash prefix.

        How it works:
            1. Set nonce = 0.
            2. Compute hash.
            3. If hash starts with the required number of '0's → done.
            4. Otherwise increment nonce and go to step 2.

        Args:
            block: The candidate Block whose nonce we are searching for.

        Returns:
            The winning hash string that satisfies the difficulty target.
        """
        target = "0" * MINING_DIFFICULTY    # e.g., "0000" for difficulty 4

        block.nonce = 0                     # Reset nonce before searching

        computed_hash = block.compute_hash()

        # Keep incrementing the nonce until the hash meets the target prefix
        while not computed_hash.startswith(target):
            block.nonce  += 1
            computed_hash = block.compute_hash()

        return computed_hash

    def mine_pending_transactions(self, miner_address: str) -> Block | None:
        """
        Collect all pending transactions into a new block and mine it.

        Steps:
          1. Ensure there are pending transactions to mine.
          2. Append a special "coinbase" reward transaction for the miner.
          3. Create a candidate Block containing all pending transactions.
          4. Run Proof of Work to find a valid nonce.
          5. Seal and append the block to the chain.
          6. Clear the mempool.
          7. Save the updated chain to disk.

        Args:
            miner_address: The wallet address that receives the block reward.

        Returns:
            The newly mined Block, or None if the mempool is empty.
        """
        if not self.pending_transactions:
            print("⚠  No pending transactions to mine.")
            return None

        # Coinbase transaction: the network rewards the miner for their work
        reward_tx = {
            "sender"   : "NETWORK",         # The blockchain itself creates new coins
            "recipient": miner_address,
            "amount"   : MINING_REWARD,
            "fee"      : 0.0,
            "note"     : "Block mining reward",
        }
        self.pending_transactions.append(reward_tx)

        # Build a candidate block on top of the current chain tip
        new_block = Block(
            index         = len(self.chain),
            transactions  = self.pending_transactions.copy(),
            previous_hash = self.last_block.hash,
        )

        # Run Proof of Work — this is the computationally intensive step
        print(f"⛏  Mining block #{new_block.index} "
              f"(difficulty={MINING_DIFFICULTY})…")

        valid_hash        = self.proof_of_work(new_block)
        new_block.hash    = valid_hash      # Seal the block with the winning hash

        # Append to chain, flush mempool, and persist
        self.chain.append(new_block)
        self.pending_transactions = []
        self.save_chain()

        print(f"✅  Block #{new_block.index} mined! "
              f"Nonce={new_block.nonce}, Hash={valid_hash[:16]}…")
        return new_block

    # ──────────────────────────────────────────────────────────────────────────
    # TRANSACTIONS
    # ──────────────────────────────────────────────────────────────────────────

    def add_transaction(
        self,
        sender   : str,
        recipient: str,
        amount   : float,
        fee      : float = 0.0,
        note     : str   = "",
    ) -> dict:
        """
        Validate and add a transaction to the pending mempool.

        Validation checks:
          - Sender and recipient addresses must be non-empty strings.
          - Amount must be a positive number.
          - Fee must be non-negative.
          - Sender must have sufficient balance (balance >= amount + fee).
            (Exception: the NETWORK address can always send — it creates coins.)

        Args:
            sender   : Sender's wallet address (public key fingerprint).
            recipient: Recipient's wallet address.
            amount   : Number of coins to transfer.
            fee      : Optional miner fee (incentivises miners to pick this txn).
            note     : Optional human-readable memo.

        Returns:
            The transaction dict that was added to the mempool.

        Raises:
            ValueError: If any validation check fails.
        """
        # ── Input validation ──────────────────────────────────────────────────
        if not sender or not recipient:
            raise ValueError("Sender and recipient addresses must not be empty.")
        if amount <= 0:
            raise ValueError("Transaction amount must be positive.")
        if fee < 0:
            raise ValueError("Transaction fee cannot be negative.")

        # ── Balance check (skip for network coinbase transactions) ────────────
        if sender != "NETWORK":
            balance = self.get_balance(sender)
            if balance < amount + fee:
                raise ValueError(
                    f"Insufficient funds: {sender} has {balance:.4f} coins "
                    f"but needs {amount + fee:.4f} (amount + fee)."
                )

        # ── Build and enqueue the transaction ────────────────────────────────
        transaction = {
            "sender"   : sender,
            "recipient": recipient,
            "amount"   : amount,
            "fee"      : fee,
            "note"     : note,
        }
        self.pending_transactions.append(transaction)
        print(f"📝  Transaction added: {sender[:8]}… → {recipient[:8]}… "
              f"| {amount} coins (fee: {fee})")
        return transaction

    # ──────────────────────────────────────────────────────────────────────────
    # BALANCES
    # ──────────────────────────────────────────────────────────────────────────

    def get_balance(self, address: str) -> float:
        """
        Calculate the confirmed balance of an address by replaying all mined
        transactions from the beginning of the chain.

        We do NOT count pending (mempool) transactions as spendable balance —
        they are not yet confirmed.

        Args:
            address: The wallet address to query.

        Returns:
            The current confirmed coin balance as a float.
        """
        balance = 0.0

        # Walk every mined block (skip genesis at index 0 — no transactions)
        for block in self.chain[1:]:
            for tx in block.transactions:
                # Receiving coins increases balance
                if tx["recipient"] == address:
                    balance += tx["amount"]
                # Sending coins decreases balance (including the fee paid)
                if tx["sender"] == address:
                    balance -= tx["amount"] + tx.get("fee", 0.0)

        return round(balance, 8)   # Cap float precision at 8 decimal places

    def get_all_balances(self) -> dict:
        """
        Return a dictionary of { address: balance } for every address that
        has ever appeared in a confirmed transaction.
        """
        addresses: set = set()

        # Collect every unique address from confirmed blocks
        for block in self.chain[1:]:
            for tx in block.transactions:
                addresses.add(tx["sender"])
                addresses.add(tx["recipient"])

        # Exclude the pseudo-address used by the network for coinbase rewards
        addresses.discard("NETWORK")

        return {addr: self.get_balance(addr) for addr in sorted(addresses)}

    # ──────────────────────────────────────────────────────────────────────────
    # CHAIN VALIDATION
    # ──────────────────────────────────────────────────────────────────────────

    def is_chain_valid(self) -> bool:
        """
        Verify the integrity of the entire chain by checking:

          1. Hash integrity     : each block's stored hash matches its recomputed hash.
          2. Chain linkage      : each block's previous_hash equals the preceding block's hash.
          3. Proof of Work      : each block's hash satisfies the difficulty target.

        Returns:
            True if every check passes for every block; False on the first failure.

        Note:
            The genesis block (index 0) is validated separately because it has
            no real predecessor.
        """
        for i in range(1, len(self.chain)):
            current  = self.chain[i]
            previous = self.chain[i - 1]

            # ── 1. Recompute and compare the stored hash ──────────────────────
            if current.hash != current.compute_hash():
                print(f"❌  Block #{i}: stored hash doesn't match recomputed hash.")
                return False

            # ── 2. Verify the chain link ──────────────────────────────────────
            if current.previous_hash != previous.hash:
                print(f"❌  Block #{i}: previous_hash doesn't match block #{i-1} hash.")
                return False

            # ── 3. Verify Proof of Work ───────────────────────────────────────
            if not current.hash.startswith("0" * MINING_DIFFICULTY):
                print(f"❌  Block #{i}: hash doesn't satisfy difficulty target.")
                return False

        print("✅  Chain is valid.")
        return True

    # ──────────────────────────────────────────────────────────────────────────
    # PERSISTENCE  (save / load)
    # ──────────────────────────────────────────────────────────────────────────

    def save_chain(self):
        """
        Serialize the entire chain to a JSON file so it survives process restarts.
        Each Block is converted to a plain dict via block.to_dict().
        """
        data = {
            "chain"               : [block.to_dict() for block in self.chain],
            "pending_transactions": self.pending_transactions,
        }
        with open(self.chain_file, "w") as f:
            json.dump(data, f, indent=2)

    def _load_chain(self):
        """
        Deserialise the chain from a JSON file saved by save_chain().
        Reconstructs full Block objects from their dict representations.
        """
        with open(self.chain_file, "r") as f:
            data = json.load(f)

        self.chain = []
        for block_dict in data["chain"]:
            # Recreate the Block object from its serialised form
            block               = Block(
                index         = block_dict["index"],
                transactions  = block_dict["transactions"],
                previous_hash = block_dict["previous_hash"],
                nonce         = block_dict["nonce"],
            )
            # Restore the timestamp and hash exactly as stored
            block.timestamp = block_dict["timestamp"]
            block.hash      = block_dict["hash"]
            self.chain.append(block)

        self.pending_transactions = data.get("pending_transactions", [])
        print(f"📂  Loaded chain with {len(self.chain)} blocks from '{self.chain_file}'.")

    # ──────────────────────────────────────────────────────────────────────────
    # HELPERS / PROPERTIES
    # ──────────────────────────────────────────────────────────────────────────

    @property
    def last_block(self) -> Block:
        """Return the most recently added block (the current chain tip)."""
        return self.chain[-1]

    @property
    def length(self) -> int:
        """Total number of blocks in the chain (including genesis)."""
        return len(self.chain)

    def get_transaction_history(self, address: str) -> list:
        """
        Return every confirmed transaction involving the given address,
        ordered from oldest to newest.

        Args:
            address: The wallet address to look up.

        Returns:
            A list of transaction dicts augmented with the block index.
        """
        history = []
        for block in self.chain[1:]:
            for tx in block.transactions:
                if tx["sender"] == address or tx["recipient"] == address:
                    history.append({**tx, "block_index": block.index})
        return history

    def print_chain(self):
        """Pretty-print every block in the chain for debugging / exploration."""
        print("\n" + "═" * 70)
        print(f"  BLOCKCHAIN  ({len(self.chain)} blocks)")
        print("═" * 70)
        for block in self.chain:
            print(f"\n  Block #{block.index}")
            print(f"    Timestamp    : {block.timestamp}")
            print(f"    Transactions : {len(block.transactions)}")
            print(f"    Nonce        : {block.nonce}")
            print(f"    Prev Hash    : {block.previous_hash[:24]}…")
            print(f"    Hash         : {block.hash[:24]}…")
        print("\n" + "═" * 70 + "\n")

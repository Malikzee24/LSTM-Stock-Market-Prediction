"""
demo.py — End-to-end demonstration of PyChain.

Runs a scripted walkthrough of the full blockchain lifecycle:
  1.  Create wallets for Alice, Bob, and Charlie.
  2.  Mine an initial block to give Alice some coins (coinbase).
  3.  Send coins between participants.
  4.  Mine those transactions into the chain.
  5.  Inspect balances and transaction histories.
  6.  Validate the chain's integrity.
  7.  Demonstrate tamper detection.

Run with:
    python demo.py
"""

import os
import sys

# Allow running demo.py from the project root directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from blockchain.blockchain import Blockchain
from wallet.wallet         import Wallet


def section(title: str):
    """Print a formatted section header."""
    print("\n" + "=" * 65)
    print(f"  {title}")
    print("=" * 65)


def main():
    print("\n" + "▓" * 65)
    print("  ₿  PyChain — Full Blockchain Demo")
    print("▓" * 65)

    # ── Step 1: Initialise blockchain ─────────────────────────────────────────
    section("1. INITIALISING BLOCKCHAIN")
    # Use a fresh demo file so each run starts clean
    if os.path.exists("demo_chain.json"):
        os.remove("demo_chain.json")

    bc = Blockchain(chain_file="demo_chain.json")
    print(f"   Chain initialised with {bc.length} block(s) (genesis only).")

    # ── Step 2: Create wallets ────────────────────────────────────────────────
    section("2. CREATING WALLETS")
    alice   = Wallet()
    bob     = Wallet()
    charlie = Wallet()
    miner   = Wallet()

    print(f"   Alice   : {alice.address}")
    print(f"   Bob     : {bob.address}")
    print(f"   Charlie : {charlie.address}")
    print(f"   Miner   : {miner.address}")

    # ── Step 3: Fund Alice via coinbase + mine ────────────────────────────────
    section("3. FUNDING ALICE (COINBASE + MINE)")
    # Add a network-issued transaction to give Alice starting funds
    bc.add_transaction("NETWORK", alice.address, 200.0, note="Initial Alice funding")
    bc.add_transaction("NETWORK", bob.address,   50.0,  note="Initial Bob funding")
    mined = bc.mine_pending_transactions(miner.address)
    print(f"\n   Block #{mined.index} mined — Alice gets 200, Bob gets 50 coins.")

    # ── Step 4: Display balances ───────────────────────────────────────────────
    section("4. BALANCES AFTER FUNDING")
    for name, wallet in [("Alice", alice), ("Bob", bob), ("Charlie", charlie), ("Miner", miner)]:
        bal = bc.get_balance(wallet.address)
        print(f"   {name:<8}: {bal:.4f} coins")

    # ── Step 5: Alice → Bob ───────────────────────────────────────────────────
    section("5. ALICE SENDS 30 COINS TO BOB (fee: 1)")
    tx1 = bc.add_transaction(alice.address, bob.address, 30.0, fee=1.0, note="Payment for coffee")
    sig1 = alice.sign_transaction(tx1)   # Alice signs to authorise
    valid = Wallet.verify_signature(alice.get_public_key_pem(), tx1, sig1)
    print(f"   Signature valid: {valid}")

    # ── Step 6: Bob → Charlie ─────────────────────────────────────────────────
    section("6. BOB SENDS 20 COINS TO CHARLIE (fee: 0.5)")
    tx2 = bc.add_transaction(bob.address, charlie.address, 20.0, fee=0.5, note="Dinner split")
    sig2 = bob.sign_transaction(tx2)
    print(f"   Bob's signature: {sig2.hex()[:32]}…")

    # ── Step 7: Mine Block 2 ──────────────────────────────────────────────────
    section("7. MINING BLOCK 2")
    mined2 = bc.mine_pending_transactions(miner.address)
    print(f"\n   Block #{mined2.index} mined. Nonce: {mined2.nonce}")

    # ── Step 8: Updated balances ──────────────────────────────────────────────
    section("8. BALANCES AFTER TRANSACTIONS")
    for name, wallet in [("Alice", alice), ("Bob", bob), ("Charlie", charlie), ("Miner", miner)]:
        bal = bc.get_balance(wallet.address)
        print(f"   {name:<8}: {bal:.4f} coins")

    # ── Step 9: Alice's transaction history ───────────────────────────────────
    section("9. ALICE'S TRANSACTION HISTORY")
    history = bc.get_transaction_history(alice.address)
    for tx in history:
        direction = "RECEIVED" if tx["recipient"] == alice.address else "SENT"
        print(f"   Block #{tx['block_index']}  {direction}  {tx['amount']} coins  "
              f"  [{tx.get('note', '')}]")

    # ── Step 10: Print full chain ──────────────────────────────────────────────
    section("10. FULL CHAIN OVERVIEW")
    bc.print_chain()

    # ── Step 11: Validate chain ────────────────────────────────────────────────
    section("11. CHAIN VALIDATION")
    bc.is_chain_valid()

    # ── Step 12: Tamper detection ──────────────────────────────────────────────
    section("12. TAMPER DETECTION DEMO")
    print("   ⚠  Attempting to tamper with Block #1's transaction data…")
    # Directly modify a stored transaction (simulates an attacker)
    bc.chain[1].transactions[0]["amount"] = 999999.0
    print("   Transaction tampered! Re-validating chain…\n")
    is_valid = bc.is_chain_valid()
    if not is_valid:
        print("   🛡  TAMPER DETECTED! The chain rejected the modification.")

    # ── Step 13: All balances ──────────────────────────────────────────────────
    section("13. ALL ACCOUNT BALANCES (before tamper)")
    # Reload from disk to get the real (untampered) state
    bc_clean = Blockchain(chain_file="demo_chain.json")
    balances = bc_clean.get_all_balances()
    print(f"   {'ADDRESS':<42} {'BALANCE':>12}")
    print("   " + "-" * 56)
    for addr, bal in balances.items():
        print(f"   {addr:<42} {bal:>12.4f}")

    print("\n\n  ✅  Demo complete. Chain saved to 'demo_chain.json'.\n")


if __name__ == "__main__":
    main()

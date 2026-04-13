"""
cli.py — Interactive command-line interface for the PyChain blockchain.

Commands available in the REPL:
  new_wallet   — Generate a new RSA wallet and save it to disk
  load_wallet  — Load an existing wallet from a JSON file
  balance      — Check the confirmed balance of any address
  send         — Create and queue a transaction
  mine         — Mine all pending transactions into a new block
  chain        — Print every block in the chain
  validate     — Verify the entire chain's integrity
  history      — Show the transaction history for an address
  balances     — Show all confirmed account balances
  pending      — List transactions waiting to be mined
  help         — Show this menu
  exit         — Quit
"""

import os
import sys

# Allow running cli.py directly from the project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from blockchain.blockchain import Blockchain
from wallet.wallet         import Wallet


# ──────────────────────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────────────────────

def divider(char: str = "─", width: int = 60):
    """Print a horizontal divider line."""
    print(char * width)


def header(title: str):
    """Print a section header."""
    divider("═")
    print(f"  {title}")
    divider("═")


def prompt(msg: str) -> str:
    """Display a prompt and return stripped user input."""
    return input(f"  › {msg}: ").strip()


# ──────────────────────────────────────────────────────────────────────────────
# COMMAND HANDLERS
# ──────────────────────────────────────────────────────────────────────────────

def cmd_new_wallet() -> Wallet | None:
    """Generate a new RSA wallet and optionally save it to disk."""
    header("NEW WALLET")
    wallet = Wallet()
    print(f"  ✅  New wallet created!")
    print(f"  Address : {wallet.address}")

    save = prompt("Save wallet to file? (y/n)").lower()
    if save == "y":
        filename = prompt("Filename (e.g. alice.json)") or "wallet.json"
        wallet.save_to_file(filename)
    return wallet


def cmd_load_wallet() -> Wallet | None:
    """Load a wallet from a JSON file."""
    header("LOAD WALLET")
    filepath = prompt("Wallet file path")
    if not os.path.exists(filepath):
        print(f"  ❌  File not found: {filepath}")
        return None
    return Wallet.load_from_file(filepath)


def cmd_balance(bc: Blockchain):
    """Query the confirmed balance of any address."""
    header("CHECK BALANCE")
    address = prompt("Wallet address")
    if not address:
        print("  ❌  Address cannot be empty.")
        return
    balance = bc.get_balance(address)
    print(f"\n  Address : {address}")
    print(f"  Balance : {balance:.8f} coins")


def cmd_send(bc: Blockchain, active_wallet: Wallet | None):
    """
    Create a new transaction from the active wallet.
    The transaction goes into the mempool until the next mine operation.
    """
    header("SEND COINS")

    if active_wallet is None:
        print("  ❌  No active wallet. Create or load one first.")
        return

    print(f"  Sending from : {active_wallet.address}")
    print(f"  Balance      : {bc.get_balance(active_wallet.address):.8f} coins\n")

    recipient = prompt("Recipient address")
    if not recipient:
        print("  ❌  Recipient address cannot be empty.")
        return

    try:
        amount = float(prompt("Amount"))
        fee    = float(prompt("Fee (0 for none)") or "0")
        note   =       prompt("Note (optional)")
    except ValueError:
        print("  ❌  Amount and fee must be numbers.")
        return

    try:
        tx = bc.add_transaction(
            sender    = active_wallet.address,
            recipient = recipient,
            amount    = amount,
            fee       = fee,
            note      = note,
        )
        # Sign the transaction with the sender's private key
        signature = active_wallet.sign_transaction(tx)
        print(f"\n  ✅  Transaction queued and signed.")
        print(f"  Signature  : {signature.hex()[:32]}…")
        print(f"  Pending txns in mempool: {len(bc.pending_transactions)}")
    except ValueError as e:
        print(f"\n  ❌  {e}")


def cmd_mine(bc: Blockchain, active_wallet: Wallet | None):
    """Mine all pending transactions into a new block."""
    header("MINE BLOCK")

    if active_wallet is None:
        miner_addr = prompt("Miner address (receives reward)")
        if not miner_addr:
            print("  ❌  A miner address is required.")
            return
    else:
        # Use the active wallet as the miner by default
        miner_addr = active_wallet.address
        print(f"  Mining to wallet: {miner_addr}")

    block = bc.mine_pending_transactions(miner_addr)
    if block:
        print(f"\n  🎉  Block #{block.index} added to chain!")
        print(f"  Hash  : {block.hash[:24]}…")
        print(f"  Nonce : {block.nonce}")
        print(f"  Txns  : {len(block.transactions)}")


def cmd_chain(bc: Blockchain):
    """Display every block in the chain."""
    bc.print_chain()


def cmd_validate(bc: Blockchain):
    """Validate the integrity of the entire chain."""
    header("VALIDATE CHAIN")
    valid = bc.is_chain_valid()
    if valid:
        print(f"\n  ✅  The chain is intact ({bc.length} blocks verified).")
    else:
        print("\n  ❌  Chain validation FAILED — tampering detected!")


def cmd_history(bc: Blockchain):
    """Show all confirmed transactions for a given address."""
    header("TRANSACTION HISTORY")
    address = prompt("Wallet address")
    if not address:
        print("  ❌  Address cannot be empty.")
        return

    history = bc.get_transaction_history(address)
    if not history:
        print(f"\n  No confirmed transactions found for {address}.")
        return

    print(f"\n  Found {len(history)} transaction(s) for {address[:16]}…\n")
    divider()
    for tx in history:
        direction = "→ RECEIVED" if tx["recipient"] == address else "← SENT"
        print(f"  Block #{tx['block_index']:>3}  {direction}")
        print(f"    From : {tx['sender']}")
        print(f"    To   : {tx['recipient']}")
        print(f"    Amt  : {tx['amount']} coins  |  Fee: {tx.get('fee', 0)}")
        if tx.get("note"):
            print(f"    Note : {tx['note']}")
        divider()


def cmd_balances(bc: Blockchain):
    """Show confirmed balances for all known addresses."""
    header("ALL BALANCES")
    balances = bc.get_all_balances()
    if not balances:
        print("  No confirmed transactions yet.")
        return
    print(f"  {'ADDRESS':<42} {'BALANCE':>14}")
    divider()
    for addr, bal in balances.items():
        print(f"  {addr:<42} {bal:>14.8f}")


def cmd_pending(bc: Blockchain):
    """List all transactions currently in the mempool."""
    header("PENDING TRANSACTIONS")
    txns = bc.pending_transactions
    if not txns:
        print("  Mempool is empty.")
        return
    print(f"  {len(txns)} transaction(s) awaiting mining:\n")
    for i, tx in enumerate(txns, 1):
        print(f"  [{i}] {tx['sender'][:16]}… → {tx['recipient'][:16]}…  "
              f"{tx['amount']} coins  (fee: {tx.get('fee', 0)})")


def cmd_help():
    """Print all available commands."""
    header("PYCHAIN — AVAILABLE COMMANDS")
    commands = [
        ("new_wallet",  "Generate a new RSA wallet"),
        ("load_wallet", "Load a wallet from a file"),
        ("balance",     "Check an address's confirmed balance"),
        ("send",        "Queue a transaction from the active wallet"),
        ("mine",        "Mine pending transactions into a new block"),
        ("chain",       "Print all blocks in the chain"),
        ("validate",    "Verify the chain's cryptographic integrity"),
        ("history",     "Show transaction history for an address"),
        ("balances",    "Show all confirmed account balances"),
        ("pending",     "List transactions waiting to be mined"),
        ("help",        "Show this menu"),
        ("exit",        "Quit PyChain"),
    ]
    for cmd, desc in commands:
        print(f"  {cmd:<15}  {desc}")
    print()


# ──────────────────────────────────────────────────────────────────────────────
# MAIN REPL LOOP
# ──────────────────────────────────────────────────────────────────────────────

def main():
    """
    Entry point: initialise the blockchain and run the interactive REPL.

    The REPL (Read-Eval-Print Loop) reads one command at a time from stdin,
    dispatches to the appropriate handler, and loops until the user types 'exit'.
    """
    print("\n" + "█" * 60)
    print("  ₿  PyChain — Python Blockchain Demo")
    print("  Type 'help' for available commands.")
    print("█" * 60 + "\n")

    # Initialise (or reload) the blockchain from disk
    bc            = Blockchain(chain_file="pychain.json")
    active_wallet : Wallet | None = None   # The wallet currently "logged in"

    # Map command strings to handler functions
    COMMANDS = {
        "new_wallet" : lambda: cmd_new_wallet(),
        "load_wallet": lambda: cmd_load_wallet(),
        "balance"    : lambda: cmd_balance(bc),
        "send"       : lambda: cmd_send(bc, active_wallet),
        "mine"       : lambda: cmd_mine(bc, active_wallet),
        "chain"      : lambda: cmd_chain(bc),
        "validate"   : lambda: cmd_validate(bc),
        "history"    : lambda: cmd_history(bc),
        "balances"   : lambda: cmd_balances(bc),
        "pending"    : lambda: cmd_pending(bc),
        "help"       : lambda: cmd_help(),
    }

    while True:
        try:
            # Show the active wallet address in the prompt if one is loaded
            wallet_hint = (
                f"[{active_wallet.address[:8]}…]" if active_wallet else "[no wallet]"
            )
            raw = input(f"\nPyChain {wallet_hint} > ").strip().lower()
        except (KeyboardInterrupt, EOFError):
            print("\n\n  👋  Goodbye!")
            break

        if not raw:
            continue

        if raw == "exit":
            print("\n  👋  Goodbye!")
            break

        if raw in ("new_wallet", "load_wallet"):
            # These commands return a wallet; update the active session
            result = COMMANDS[raw]()
            if result is not None:
                active_wallet = result
                print(f"\n  ✅  Active wallet set to: {active_wallet.address}")
        elif raw in COMMANDS:
            COMMANDS[raw]()
        else:
            print(f"  ❓  Unknown command '{raw}'. Type 'help' for options.")


if __name__ == "__main__":
    main()

"""One-time cleanup of duplicate blockchain blocks."""
from security.blockchain import get_connection, get_chain, init_blockchain_table, verify_chain

init_blockchain_table()

with get_connection() as c:
    c.execute("DELETE FROM blockchain WHERE id NOT IN (SELECT MIN(id) FROM blockchain GROUP BY index_num)")
    c.commit()

chain = get_chain()
print("Total blok setelah cleanup:", len(chain))
valid, errors = verify_chain()
print("Chain valid:", valid)
if errors:
    for e in errors:
        print("  ERROR:", e)
for b in chain:
    print(f"  Block {b['index']}: prev={b['previous_hash'][:10]}..., curr={b['current_hash'][:10]}...")

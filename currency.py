

import math
import time

SPREAD = 0.005  # 0.5% bank spread applied to reverse rates (makes it realistic)

# Direct quoted rates: (from, to) -> rate.   Edit/extend freely.
# Reverse rate is generated automatically as (1/rate) * (1 - SPREAD).
BASE_RATES = {
    ("USD", "BDT"): 122.00,
    ("USD", "EUR"): 0.92,
    ("USD", "GBP"): 0.79,
    ("USD", "INR"): 83.50,
    ("USD", "JPY"): 150.00,
    ("EUR", "GBP"): 0.86,
    ("EUR", "BDT"): 132.00,
    ("INR", "BDT"): 1.45,   # slightly worse than going via USD (1.4538), no arbitrage
}


# ----------------------------------------------------------------------
# Graph building
# ----------------------------------------------------------------------
def build_rates(base):
    """Return dict {(u, v): rate} containing both directions."""
    rates = {}
    for (u, v), r in base.items():
        rates[(u, v)] = r
        rates[(v, u)] = (1.0 / r) * (1.0 - SPREAD)
    return rates


def build_edges(rates):
    """Edge list with weight = -log(rate). Returns (nodes, edges)."""
    nodes = sorted({c for pair in rates for c in pair})
    edges = [(u, v, -math.log(r)) for (u, v), r in rates.items()]
    return nodes, edges


# ----------------------------------------------------------------------
# Algorithm 1: Bellman-Ford  (best conversion path)
# ----------------------------------------------------------------------
def bellman_ford(nodes, edges, source):
    """
    Single-source shortest path in -log space.
    Returns (dist, prev, has_negative_cycle).
    """
    dist = {n: math.inf for n in nodes}
    prev = {n: None for n in nodes}
    dist[source] = 0.0

    for _ in range(len(nodes) - 1):
        changed = False
        for u, v, w in edges:
            if dist[u] + w < dist[v] - 1e-12:
                dist[v] = dist[u] + w
                prev[v] = u
                changed = True
        if not changed:          # early stop optimisation
            break

    # one more pass: if anything still relaxes -> negative cycle (arbitrage)
    negative_cycle = any(dist[u] + w < dist[v] - 1e-12 for u, v, w in edges)
    return dist, prev, negative_cycle


def get_path(prev, source, target):
    path, seen = [], set()
    cur = target
    while cur is not None and cur not in seen:
        seen.add(cur)
        path.append(cur)
        cur = prev[cur]
    path.reverse()
    return path if path and path[0] == source else []


# ----------------------------------------------------------------------
# Algorithm 2: Arbitrage detection (Bellman-Ford from a virtual source)
# ----------------------------------------------------------------------
def find_arbitrage(nodes, edges):
    """Return a list of currencies forming an arbitrage cycle, or None."""
    dist = {n: 0.0 for n in nodes}       # virtual source connected to all nodes
    prev = {n: None for n in nodes}
    last = None

    for _ in range(len(nodes)):
        last = None
        for u, v, w in edges:
            if dist[u] + w < dist[v] - 1e-12:
                dist[v] = dist[u] + w
                prev[v] = u
                last = v
        if last is None:
            return None                  # no negative cycle

    # walk back V times to be sure we are inside the cycle
    x = last
    for _ in range(len(nodes)):
        x = prev[x]
    cycle, cur = [x], prev[x]
    while cur != x:
        cycle.append(cur)
        cur = prev[cur]
    cycle.append(x)
    cycle.reverse()
    return cycle


# ----------------------------------------------------------------------
# Converter logic
# ----------------------------------------------------------------------
def convert(amount, src, dst, rates, nodes, edges):
    if src == dst:
        print(f"\n  Same currency: {amount:,.2f} {src} = {amount:,.2f} {dst}")
        return

    start = time.perf_counter()
    dist, prev, neg = bellman_ford(nodes, edges, src)
    elapsed = (time.perf_counter() - start) * 1000

    if neg:
        # Best-path is undefined when an arbitrage cycle exists (you could loop forever).
        cycle = find_arbitrage(nodes, edges)
        print("\n  [!] Rate table is inconsistent: arbitrage cycle found.")
        if cycle:
            print(f"      Cycle: {' -> '.join(cycle)}")
        direct = rates.get((src, dst))
        if direct is not None:
            print(f"  Using the direct rate instead: 1 {src} = {direct:.6f} {dst}")
            print(f"  Result: {amount:,.2f} {src} = {amount * direct:,.2f} {dst}")
        else:
            print("  No direct rate available. Fix the rates with option 3 and try again.")
        return

    if dist[dst] == math.inf:
        print("  No conversion path found.")
        return

    best_rate = math.exp(-dist[dst])
    path = get_path(prev, src, dst)

    print(f"\n  Best path     : {' -> '.join(path)}")
    print(f"  Effective rate: 1 {src} = {best_rate:.6f} {dst}")
    print(f"  Result        : {amount:,.2f} {src} = {amount * best_rate:,.2f} {dst}")

    direct = rates.get((src, dst))          # O(1) hash lookup
    if direct is not None:
        print(f"  Direct rate   : 1 {src} = {direct:.6f} {dst}"
              f"  ({amount * direct:,.2f} {dst})")
        if best_rate > direct + 1e-9:
            gain = (best_rate / direct - 1) * 100
            print(f"  >> Indirect path is {gain:.2f}% better than the direct rate!")
    print(f"  Bellman-Ford time: {elapsed:.4f} ms "
          f"(V={len(nodes)}, E={len(edges)})")


def show_rates(rates):
    print("\n  Direct exchange rates:")
    for (u, v), r in sorted(rates.items()):
        print(f"    1 {u} = {r:.6f} {v}")


def ask_currency(prompt, nodes):
    while True:
        c = input(prompt).strip().upper()
        if c in nodes:
            return c
        print(f"  Unknown currency. Available: {', '.join(nodes)}")


def ask_amount():
    while True:
        try:
            a = float(input("  Amount: "))
            if a < 0:
                raise ValueError
            return a
        except ValueError:
            print("  Please enter a valid non-negative number.")


# ----------------------------------------------------------------------
# Main menu
# ----------------------------------------------------------------------
def main():
    base = dict(BASE_RATES)
    rates = build_rates(base)
    nodes, edges = build_edges(rates)

    while True:
        print("\n=========== SMART CURRENCY CONVERTER ===========")
        print(" 1. Convert currency (best path)")
        print(" 2. Show all rates")
        print(" 3. Update a rate")
        print(" 4. Exit")
        choice = input(" Choose: ").strip()

        if choice == "1":
            print(f"  Currencies: {', '.join(nodes)}")
            src = ask_currency("  From: ", nodes)
            dst = ask_currency("  To  : ", nodes)
            amt = ask_amount()
            convert(amt, src, dst, rates, nodes, edges)

        elif choice == "2":
            show_rates(rates)

        elif choice == "3":
            u = ask_currency("  From: ", nodes)
            v = ask_currency("  To  : ", nodes)
            try:
                r = float(input("  New rate: "))
                if r <= 0:
                    raise ValueError
            except ValueError:
                print("  Rate must be a positive number.")
                continue
            base[(u, v)] = r
            base.pop((v, u), None)       # avoid duplicate/conflicting pair
            rates = build_rates(base)
            nodes, edges = build_edges(rates)
            print("  Rate updated.")

        elif choice == "4":
            print("  Goodbye!")
            break
        else:
            print("  Invalid choice.")


if __name__ == "__main__":
    main()

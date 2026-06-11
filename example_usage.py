from katib import KatibMemory, ContextCard
import datetime


def main():
    mem = KatibMemory()

    # create an engram card
    k = mem.create_card(card_type="engram", origin_project="proj-alpha", domain_tags=["#python", "#utils"], ttl=3600)

    # create another engram card
    e = mem.create_card(card_type="engram", origin_project="proj-beta", domain_tags=["#python", "#bug"], cause="IndexError")

    print("All hot cards:")
    for c in mem.get_hot_cards():
        print(f"- {c.card_type} {c.id} tags={c.domain_tags}")

    # register an occurrence (error frequency increases weight)
    c_mutated = mem.get_card(e.id)
    c_mutated.register_occurrence()
    # update in registry
    mem.update_card(e.id, priority_weight=c_mutated.priority_weight)
    
    # fetch the updated card from registry
    fetched_e = mem.get_card(e.id)
    print(f"Error card failure_count={fetched_e.failure_count}, priority_weight={fetched_e.priority_weight:.3f}")

    # filter by tag
    py = mem.get_cards_by_tags(["#python"])
    print(f"Cards with #python: {[c.id for c in py]}")

    # simulate ttl expiration and demote
    old = ContextCard(card_type="engram", domain_tags=["#old"], ttl=1)
    past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=2)
    old.created_at = past
    old.last_accessed_at = past
    mem.add_card(old)
    demoted = mem.demote_expired_to_cold()
    print(f"Demoted {demoted} expired cards to cold")


if __name__ == "__main__":
    main()

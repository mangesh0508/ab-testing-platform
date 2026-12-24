"""Four finished example tests, produced by the real shop and the real rule, not typed in. The random seeds were not picked for the result."""
from db import connect
from experiments import create, pick_truth, record
from shop import create_app

EXAMPLES = [("Free delivery message", "delivery", "purchase", 0.06, 0.02, "better"), ("Green button", "button", "basket", 0.12, 0.02, "same"),
            ("Old price crossed out", "price", "purchase", 0.08, 0.02, "worse"), ("Customer reviews", "reviews", "basket", 0.15, 0.02, "broken")]


class DirectLink:
    def running(self, experiment_id):
        return "button"

    def send(self, experiment_id, events):
        with connect() as con:
            return record(con, experiment_id, events)


def main():
    import json
    shop = create_app(DirectLink(), background=False)
    with connect() as con:
        if con.execute("SELECT 1 FROM app.experiments WHERE owner_id IS NULL AND status = 'finished' HAVING count(*) = %s", (len(EXAMPLES),)).fetchone():
            print("The example tests are already there.")
            return
        con.execute("DELETE FROM app.experiments WHERE owner_id IS NULL")
    for seed, (name, change, metric, baseline, effect, kind) in enumerate(EXAMPLES, 1):
        with connect() as con:
            e = create(con, None, name, change, metric, baseline, effect)
            truth = pick_truth(e, kind)
            con.execute("UPDATE app.experiments SET truth = %s WHERE experiment_id = %s", (json.dumps(truth), e["experiment_id"]))
        shop.simulate(e["experiment_id"], metric, e["planned"], truth, seed, pause=0)
        with connect() as con:
            print(name, "->", con.execute("SELECT verdict FROM app.experiments WHERE experiment_id = %s", (e["experiment_id"],)).fetchone()["verdict"])


if __name__ == "__main__":
    main()

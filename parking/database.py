"""MongoDB schema, conditional updates and least-privilege lab roles."""
from datetime import datetime, timedelta, timezone

from pymongo.write_concern import WriteConcern

from .model import Bay, NEVER

EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)
FIELDS = {"_id": "int", "occupied": "bool", "lastConfirmedAt": ["date", "null"],
          "lastChangedAt": ["date", "null"], "lastAcceptedSequence": "int"}
VALIDATOR = {"$jsonSchema": {"bsonType": "object", "required": list(FIELDS),
                             "additionalProperties": False,
                             "properties": {key: {"bsonType": kind} for key, kind in FIELDS.items()}}}


def stamp(second):
    return EPOCH + timedelta(seconds=second) if second >= 0 else None


def second(date):
    return int((date.replace(tzinfo=timezone.utc) - EPOCH).total_seconds()) if date else NEVER


def reset_slots(db, count):
    collection = db.parking_slots
    collection.delete_many({})
    collection.insert_many([{"_id": i, "occupied": False, "lastConfirmedAt": None,
                             "lastChangedAt": None, "lastAcceptedSequence": -1}
                            for i in range(1, count + 1)])


def writer(collection, slot):
    def persist(expected, sequence, occupied, changed):
        values = {"occupied": occupied, "lastAcceptedSequence": sequence,
                  "lastConfirmedAt": stamp(sequence), "lastChangedAt": stamp(changed)}
        result = collection.update_one({"_id": slot, "lastAcceptedSequence": expected},
                                       {"$set": values})
        if result.matched_count == result.modified_count == 1:
            return result.modified_count
        # A lost acknowledgement can lead to an exact retry of an applied write.
        if collection.find_one({"_id": slot, **values}, {"_id": 1}) is None:
            raise RuntimeError(f"Conflicting writer or missing seed document for bay {slot}")
        return 0
    return persist


def restore(document):
    seq = document["lastAcceptedSequence"]
    return Bay(document["occupied"], seq, second(document["lastChangedAt"]), seq)


def configure(db, passwords):
    db.create_collection("parking_slots", validator=VALIDATOR, validationAction="error")
    for name, actions in (("gateway", ["find", "update"]), ("display", ["find"])):
        db.command("createRole", name,
                   privileges=[{"resource": {"db": db.name, "collection": "parking_slots"},
                                "actions": actions}], roles=[])
        db.command("createUser", name, pwd=passwords[name], roles=[name])


def journaled(db):
    return db.get_collection("parking_slots", write_concern=WriteConcern(w=1, j=True))


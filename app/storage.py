import json
from urllib.parse import quote_plus


def mongo_uri(env):
    user = env.get("MONGO_USERNAME")
    password = env.get("MONGO_PASSWORD")
    if user is None and password is None:
        return env.get("MONGODB_URI", "mongodb://localhost:27017/")
    if not user or not password:
        raise ValueError("Both MongoDB credentials are required")
    host = env.get("MONGO_HOST", "mongo")
    return (f"mongodb://{quote_plus(user)}:{quote_plus(password)}"
            f"@{host}:27017/flask_db?authSource=flask_db")


def insert(collection, document):
    if not isinstance(document, dict):
        return {"error": "Body must be a JSON object"}, 400
    # Python accepts NaN and infinities, but clients cannot parse them as JSON.
    try:
        json.dumps(document, allow_nan=False, ensure_ascii=False).encode("utf-8")
    except ValueError:
        return {"error": "Invalid JSON value"}, 400
    collection.insert_one(document)
    return {"status": "Data inserted"}, 201


def read_all(collection):
    return list(collection.find({}, {"_id": 0}))

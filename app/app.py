import os
from datetime import datetime, timezone

from bson.errors import InvalidDocument
from flask import Flask, jsonify, request
from pymongo import MongoClient
from pymongo.errors import DocumentTooLarge, DuplicateKeyError, PyMongoError

from storage import insert, mongo_uri, read_all

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
client = MongoClient(mongo_uri(os.environ), connect=False, timeoutMS=3000)
collection = client.flask_db.data


@app.get("/")
def index():
    return f"Welcome to the Flask app! The current time is: {datetime.now(timezone.utc)}"


@app.get("/data")
def get_data():
    return jsonify(read_all(collection))


@app.post("/data")
def post_data():
    try:
        body, status = insert(collection, request.get_json(silent=True))
    except DuplicateKeyError:
        return jsonify(error="Duplicate document key"), 409
    except (InvalidDocument, DocumentTooLarge, OverflowError):
        return jsonify(error="Invalid MongoDB document"), 400
    return jsonify(body), status


@app.errorhandler(413)
def too_large(_error):
    return jsonify(error="Request body exceeds 1 MiB"), 413


@app.errorhandler(PyMongoError)
def database_unavailable(_error):
    return jsonify(error="Database unavailable"), 503


@app.get("/healthz")
def healthz():
    return "ok", 200


@app.get("/readyz")
def readyz():
    # A real read checks the app user's grant even when the collection is empty.
    collection.find_one({}, {"_id": 1})
    return "ok", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

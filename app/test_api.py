"""Run at image build time with real Flask and a mocked MongoDB collection."""
import unittest
from unittest.mock import patch

import app
from pymongo.errors import DuplicateKeyError, ServerSelectionTimeoutError


class Routes(unittest.TestCase):
    def setUp(self):
        mocked = patch.object(app, "collection")
        self.db = mocked.start()
        self.addCleanup(mocked.stop)
        self.http = app.app.test_client()

    def test_home(self):
        self.assertTrue(self.http.get("/").data.startswith(
            b"Welcome to the Flask app! The current time is: "))

    def test_post(self):
        obj = {"key": "value"}
        result = self.http.post("/data", json=obj)
        self.assertEqual((result.status_code, result.json), (201, {"status": "Data inserted"}))
        self.db.insert_one.assert_called_once_with(obj)

    def test_invalid(self):
        for body in ["[]", "null", "{", "42"]:
            response = self.http.post("/data", data=body, content_type="application/json")
            self.assertEqual(response.status_code, 400)
        self.db.insert_one.assert_not_called()

    def test_invalid_numbers(self):
        for value in ("NaN", "Infinity", "1e999"):
            with self.subTest(value=value):
                response = self.http.post("/data", data='{"x":[' + value + ']}',
                                          content_type="application/json")
                self.assertEqual(response.status_code, 400)
        self.db.insert_one.assert_not_called()

    def test_oversize_body(self):
        response = self.http.post("/data", json={"text": "x" * 1024**2})
        self.assertEqual(response.status_code, 413)
        self.assertTrue(response.is_json)
        self.db.insert_one.assert_not_called()

    def test_get(self):
        self.db.find.return_value = iter([{"k": 1}])
        self.assertEqual(self.http.get("/data").json, [{"k": 1}])
        self.db.find.assert_called_once_with({}, {"_id": 0})

    def test_duplicate(self):
        self.db.insert_one.side_effect = DuplicateKeyError("duplicate")
        self.assertEqual(self.http.post("/data", json={"_id": "x"}).status_code, 409)

    def test_outage(self):
        self.assertEqual(self.http.get("/readyz").status_code, 200)
        self.db.find_one.side_effect = self.db.find.side_effect = ServerSelectionTimeoutError("private")
        self.assertEqual(self.http.get("/readyz").status_code, 503)
        self.assertEqual(self.http.get("/healthz").status_code, 200)
        reply = self.http.get("/data")
        self.assertEqual(reply.status_code, 503)
        self.assertNotIn(b"private", reply.data)

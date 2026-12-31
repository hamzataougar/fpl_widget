"""API FPL simulée à partir de tests/fixtures/api.json.gz (voir make_fixtures.py)."""
import gzip
import json
import os
import shutil
import tempfile
from unittest import mock

import requests

import fpl_core as core

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "api.json.gz")
_CACHE = {}


def responses():
    if not _CACHE:
        with gzip.open(FIXTURE, "rt", encoding="utf-8") as f:
            _CACHE.update(json.load(f))
    return _CACHE


def not_found(path):
    resp = requests.Response()
    resp.status_code = 404
    return requests.HTTPError("404 for %s" % path, response=resp)


def fake_fetch(path):
    data = responses()
    if path not in data:
        raise not_found(path)
    return json.loads(json.dumps(data[path]))       # copie : les tests peuvent modifier


class OfflineAPI:
    """Contexte : fetch() lit les réponses enregistrées, aucun téléchargement d'image,
    et tous les fichiers du widget vont dans un dossier temporaire."""

    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix="fpl-test-")
        d = self.dir
        self.patches = [
            mock.patch.object(core, "fetch", side_effect=fake_fetch),
            mock.patch.object(core, "_download", return_value=None),
            mock.patch.multiple(
                core, DATA_DIR=d, STATE_FILE=os.path.join(d, "state.json"),
                NOTIFY_FILE=os.path.join(d, "notified.json"), CONFIG_DIR=d,
                CONFIG_FILE=os.path.join(d, "config.json"), LIVE_DIR=os.path.join(d, "live"),
                API_CACHE_DIR=os.path.join(d, "api"), PRED_DIR=os.path.join(d, "pred"),
                LOG_DIR=os.path.join(d, "logs"),
                ENTRIES_DIR=os.path.join(d, "entries"), UI_FILE=os.path.join(d, "ui.json"),
                PHOTO_DIR=os.path.join(d, "photos"), BADGE_DIR=os.path.join(d, "badges")),
        ]
        for p in self.patches:
            p.start()
        core.apply_config(dict(core.DEFAULT_CONFIG))
        return self

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()
        shutil.rmtree(self.dir, ignore_errors=True)
        return False

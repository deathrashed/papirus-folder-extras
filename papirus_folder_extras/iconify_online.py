"""Search Iconify and cache artwork downloaded for previews and installation."""
import json
from xml.etree import ElementTree as ET

from PySide6.QtCore import QIODevice, QObject, QSaveFile, QUrl, QUrlQuery, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from .generate import ICONIFY_ID, external_mark

PAGE_SIZE = 64


class IconifyClient(QObject):
    search_finished = Signal(int, list, bool, str)
    icon_finished = Signal(str, str)

    def __init__(self, base_url, directory, parent):
        super().__init__(parent)
        self.base_url = base_url
        self.directory = directory
        self.network = QNetworkAccessManager(self)
        self.pending = set()
        self.colour_sets = set()

    def request(self, path, parameters, receive):
        url = QUrl(self.base_url + path)
        query = QUrlQuery()
        for key, value in parameters.items():
            query.addQueryItem(key, str(value))
        url.setQuery(query)
        request = QNetworkRequest(url)
        request.setTransferTimeout(12000)
        reply = self.network.get(request)

        def finished():
            error = "" if reply.error() == QNetworkReply.NetworkError.NoError else reply.errorString()
            data = bytes(reply.readAll()) if not error else b""
            reply.deleteLater()
            receive(data, error)

        reply.finished.connect(finished)

    def search(self, token, text, expand=False):
        prefix, colon, term = text.partition(":")
        params = {"query": term.strip() if colon else text, "limit": 999 if expand else PAGE_SIZE}
        if colon:
            params["prefix"] = prefix.strip()
        if not params["query"]:
            self.search_finished.emit(token, [], False, "")
            return

        def receive(data, error):
            names, has_more = [], False
            if not error:
                try:
                    results = json.loads(data)
                    raw = results["icons"]
                    if not isinstance(raw, list):
                        raise TypeError("Invalid search results.")
                    names = [name for name in raw if isinstance(name, str) and ICONIFY_ID.fullmatch(name)]
                    collections = results.get("collections", {})
                    if isinstance(collections, dict):
                        self.colour_sets.update(prefix for prefix, info in collections.items()
                                                if isinstance(info, dict) and info.get("palette") is True)
                    has_more = not expand and len(raw) == PAGE_SIZE
                except (ValueError, TypeError, KeyError) as failure:
                    error = str(failure)
            self.search_finished.emit(token, names, has_more, error)

        self.request("/search", params, receive)

    def icon_path(self, name):
        return self.directory / f"{name}.svg"

    def fetch(self, name):
        path = self.icon_path(name)
        if path.is_file() or name in self.pending:
            return
        self.pending.add(name)
        prefix, slug = name.split(":")

        def receive(data, error):
            self.pending.discard(name)
            if not error:
                try:
                    external_mark(data)
                    self.directory.mkdir(parents=True, exist_ok=True)
                    output = QSaveFile(str(path))
                    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
                        raise OSError(output.errorString())
                    if output.write(data) != len(data) or not output.commit():
                        raise OSError(output.errorString())
                except (OSError, ValueError, KeyError, ET.ParseError) as failure:
                    error = str(failure)
            self.icon_finished.emit(name, error)

        self.request(f"/{prefix}/{slug}.svg", {}, receive)

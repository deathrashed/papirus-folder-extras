"""Search local catalogues and merge matching online hits without losing checks."""
from xml.etree import ElementTree as ET

from . import generate

SIMPLE = "Simple Icons"
DASHBOARD = "Dashboard Icons"
LOBE = "Lobe Icons"
THESVG = "theSVG"
LUCIDE = "Iconify · Lucide"
MDI = "Iconify · Material Design"
ICONIFY = "Iconify · Custom collection"
MY_SVGS = "My SVGs"
ONLINE = "Iconify · Search all"
ALL = "Search all"
KINDS = {SIMPLE: "simple-icons", DASHBOARD: "dashboard-icons", LOBE: "lobe-icons",
         THESVG: "thesvg", MY_SVGS: "custom-icons", ONLINE: "iconify-cache"}
COLLECTIONS = (LUCIDE, MDI, ICONIFY)


class CatalogueSearch:
    def __init__(self, catalogues):
        self.catalogues = catalogues
        self.selections = {ALL: set(), ONLINE: set()}
        self.token = 0
        self.loaded = {}
        self.matches = {}
        self.checked = set()
        self.online = self.results_only = False
        self.labels = {}

    def open(self, name):
        self.name = name
        self.online = name in (ONLINE, ALL)
        self.checked = self.selections.get(name, set())
        self.loaded.clear()
        self.labels = {}
        self.coloured = {}
        self.local_iconify = {}
        errors = []
        for source in self.catalogues if name == ALL else (name,):
            if source == ONLINE:
                continue
            directory = self.catalogues[source]
            if not directory.exists():
                continue
            try:
                catalogue = generate.Catalogue(KINDS.get(source, "iconify"), directory)
                self.loaded[source] = catalogue
                for slug, path in catalogue.sources.items():
                    label = slug
                    if source == SIMPLE:
                        try:
                            label = ET.parse(path).getroot().findtext(generate.tag("title")) or slug
                        except (ET.ParseError, OSError):
                            pass
                    if source in COLLECTIONS and name == ALL:
                        identity = catalogue.collection["prefix"] + ":" + slug
                        if identity in self.local_iconify:
                            continue
                        self.local_iconify[identity] = (source, slug)
                    self.labels[source, slug] = label
            except (OSError, ValueError, TypeError, KeyError) as failure:
                errors.append(f"{source}: {failure}")
        self.checked.difference_update({key for key in self.checked if key[0] != ONLINE and key not in self.labels})
        return errors

    def filter(self, query, variant, *, browse=False):
        self.token += 1
        self.variant = variant.lower()
        self.results_only = self.online or self.name in (LOBE, THESVG) or bool(variant)
        self.matches.clear()
        if query or not self.online or browse:
            terms = query.casefold().split()
            for key, label in self.labels.items():
                text = f"{label} {key[1]}".casefold()
                if all(term in text for term in terms) and self.matches_variant(*key):
                    self.matches[key] = label
        return self.token

    def merge(self, token, names, colour_sets):
        if token != self.token or not self.online:
            return None
        added = []
        for slug in names:
            key = ONLINE, slug
            if key in self.matches or self.local_iconify.get(slug) in self.matches:
                continue
            if self.matches_variant(*key, colour_sets):
                self.matches[key] = slug
                added.append(key)
        return added

    def matches_variant(self, source, slug, colour_sets=()):
        if not self.variant:
            return True
        variant = self.variant
        if slug.endswith(("-dark", "-light", "-color")):
            return slug.endswith("-" + variant)
        if variant != "color":
            return False
        if source == ONLINE:
            return slug.partition(":")[0] in colour_sets
        key = source, slug
        if key not in self.coloured:
            self.coloured[key] = self.loaded[source].has_colour(slug)
        return self.coloured[key]

    def identity(self, key):
        source, slug = key
        return "iconify:" + slug if source == ONLINE else self.loaded[source].identity(slug)

    def available(self, installed):
        sources = {source for _, source, _ in installed.values() if source}
        legacy = {stem for stem, (_, source, _) in installed.items() if not source}
        for key in self.matches:
            name, slug = key
            if self.identity(key) in sources:
                continue
            if legacy:
                stem = ("folder-extra-iconify-" + slug.replace(":", "-") if name == ONLINE
                        else self.loaded[name].stem(slug))
                if stem in legacy:
                    continue
            yield key

    def check(self, key, checked):
        if checked:
            self.checked.add(key)
        else:
            self.checked.discard(key)

    @property
    def can_select(self):
        return bool(self.matches.keys() - self.checked) if self.results_only else len(self.checked) < len(self.labels)

    def check_all(self, checked):
        if checked:
            self.checked.update(self.matches if self.results_only else self.labels)
        else:
            self.checked.clear()

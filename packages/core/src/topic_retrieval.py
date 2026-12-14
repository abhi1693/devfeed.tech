"""Local, generation-scoped topic retrieval. A hit is never a classification."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from itertools import chain
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from devfeed_core.json_types import JsonValue

if TYPE_CHECKING:
    from devfeed_core.analysis import CatalogItem

# A shared hosting domain is not a project's identity. Require the complete owner
# and repository path for hosts on which unrelated projects share an origin.
REPOSITORIES = frozenset({"github.com", "gitlab.com", "bitbucket.org", "codeberg.org"})
SHARED_HOSTS = REPOSITORIES | {"medium.com", "dev.to", "npmjs.com", "pypi.org", "docs.rs"}
ADDITIONAL_TOPICS = 20


def site_key(url: str | None) -> str:
    try:
        parts = urlsplit(url or "")
        host = (parts.hostname or "").lower().rstrip(".").removeprefix("www.")
    except ValueError:
        return ""
    if parts.scheme not in {"https", "http"} or not host or parts.username is not None:
        return ""
    if host in REPOSITORIES:
        path = parts.path.strip("/").split("/")
        if len(path) < 2 or not all(path[:2]):
            return ""
        return f"{host}/{path[0]}/{path[1].removesuffix('.git')}".casefold()
    return "" if host in SHARED_HOSTS else host


def site_keys(url: str | None) -> set[str]:
    key = site_key(url)
    if not key:
        return set()
    keys = {key}
    if "/" not in key and key.startswith(("blog.", "docs.", "developer.", "developers.")):
        parent = key.split(".", 1)[1]
        if parent not in SHARED_HOSTS:
            keys.add(parent)
    return keys


class TopicIndex:
    """BM25 and exact project identities, independent of the tag vocabulary."""

    def __init__(self, topics: Sequence[CatalogItem]) -> None:
        from devfeed_core.analysis import candidate_text

        self.topics = topics
        self.sites: dict[str, list[int]] = defaultdict(list)
        self.ids = {item["id"]: i for i, item in enumerate(topics)}
        self.terms: dict[str, list[tuple[int, str, int]]] = defaultdict(list)
        documents = []
        self.host_labels: dict[str, list[int]] = defaultdict(list)
        for i, item in enumerate(topics):
            if site := site_key(item.get("website_url")):
                self.sites[site].append(i)
            # An exact project label in a publisher domain is a secondary signal
            # for topics that have no registered site. Require independent evidence.
            slug = item["slug"]
            if len(slug) >= 4 and not item.get("website_url"):
                self.host_labels[slug].append(i)
            for spelling in dict.fromkeys((item["name"], item["slug"], *item.get("aliases", []))):
                term = candidate_text(spelling).strip()
                if term:
                    self.terms[term.split()[0]].append((i, f" {term} ", min(25, 8 + len(term))))
            for keyword in item.get("keywords", []):
                if term := candidate_text(keyword).strip():
                    self.terms[term.split()[0]].append((i, f" {term} ", 1))
            text = " ".join(filter(None, (item.get("description"), item.get("ai_description"))))
            documents.append(Counter(re.findall(r"[\w+#]{3,}", candidate_text(text))))
        # Compile postings once per catalog revision. Very long descriptions and
        # repeated words should not drown out a product explicitly named in a title.
        self.postings: dict[str, list[tuple[int, float]]] = defaultdict(list)
        average = sum(map(Counter.total, documents)) / max(1, len(documents)) or 1
        frequencies = Counter(word for doc in documents for word in doc)
        self.specificity = {
            term: min(1.0, math.log((len(documents) + 1) / (count + 0.5)) / 6.5)
            for term, count in frequencies.items()
        }
        for i, doc in enumerate(documents):
            norm = 1.2 * (0.25 + 0.75 * doc.total() / average)
            for word, count in doc.items():
                idf = math.log((len(documents) + 1) / (frequencies[word] + 0.5))
                self.postings[word].append((i, idf * 2.2 * count / (count + norm)))

    def rank(self, snapshot: Mapping[str, JsonValue], legacy: Sequence[int]) -> list[int]:
        from devfeed_core.analysis import candidate_evidence

        identities: Counter[int] = Counter()
        lexical: dict[int, float] = defaultdict(float)
        raw = " ".join(str(snapshot.get(k) or "") for k in ("title", "source_summary", "text"))
        for text, weight in candidate_evidence(snapshot):
            strongest: dict[int, int] = {}
            for word in sorted(set(text.split())):
                for i, term, score in self.terms.get(word, ()):
                    if term in text:
                        strongest[i] = max(score, strongest.get(i, 0))
                for i, value in self.postings.get(word, ()):
                    lexical[i] += weight * value
            for i, strength in strongest.items():
                title = self.topics[i]["name"]
                factor = self.specificity.get(title.casefold(), 1.0)
                if title.isupper() and title not in raw:
                    factor *= 0.15
                if "(disambiguation)" in title.casefold():
                    factor *= 0.1
                identities[i] += max(1, round(weight * strength * factor))
        for key in site_keys(str(snapshot.get("url") or "")):
            matches = self.sites.get(key, [])
            if len(matches) == 1:
                identities[matches[0]] += 200 if "/" in key else 120
            elif not matches and "/" not in key:
                labels = self.host_labels.get(key.split(".", 1)[0], [])
                if len(labels) == 1 and identities[labels[0]]:
                    identities[labels[0]] += 80
        # One hop only, with independent textual evidence. A high-degree neighbor
        # or generic related_to link must never manufacture a subject.
        linked = {
            self.ids[target]
            for i, score in identities.items()
            if score >= 10
            for target in self.topics[i].get("neighbors", [])
            if target in self.ids
        }
        # Normalize for article length: an incidental match on a common word
        # must not crowd a named library out of the first positions.
        score_by_id = {
            i: identities[i] + 3 * math.log1p(lexical[i]) + (5 if i in linked else 0)
            for i in identities.keys() | lexical.keys()
            if identities[i] or not re.fullmatch(r"CVE-\d+-\d+", self.topics[i]["name"], re.I)
        }
        ranked = sorted(
            score_by_id, key=lambda i: (-score_by_id[i], self.topics[i]["name"].casefold(), i)
        )
        # Keep an additive rescue window. Pure rank fusion loses rare legacy hits
        # at the cutoff, so every original candidate still has a place.
        head = ranked[:ADDITIONAL_TOPICS]
        fused: dict[int, float] = {}
        pool = set(legacy).union(head)
        for lane in (legacy, ranked):
            for position, i in enumerate(lane, 1):
                if i in pool:
                    fused[i] = fused.get(i, 0) + 1 / (20 + position)
        return list(dict.fromkeys(chain(head, sorted(fused, key=lambda i: -fused[i]))))

#!/usr/bin/env python3
"""
The Remote Settings collections that decide what a page can see, bundled as
dumps so the browser never polls Mozilla's servers (rule
no-background-traffic in ci/tribal-rules.yml).

Run after a Firefox version bump, then commit what it writes:
    python3 scripts/remote_settings.py pin
"""

import base64
import hashlib
import io
import json
import os
import re
import shutil
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = os.path.join(HERE, 'data', 'remote-settings.json')
DUMPS = os.path.join(HERE, '..', 'additions', 'services', 'settings', 'dumps', 'main')
SECURITY_STATE = os.path.join(DUMPS, '..', 'security-state')
UPSTREAM = os.path.join(HERE, '..', 'upstream.sh')
SERVER = 'https://firefox.settings.services.mozilla.com/v1'
COLLECTIONS = (
    'bounce-tracking-protection-exceptions',
    'fingerprinting-protection-overrides',
    # The model servers Firefox may use: without them SpeechRecognition.available()
    # says "unavailable" for every language.
    'ml-model-allow-deny-list',
    'partitioning-exempt-urls',
    'query-stripping',
    'tracking-protection-lists',
    'url-classifier-exceptions',
)
VERSION_TERM = re.compile(r'env\.version\|versionCompare\("(\d+)\.0a1"\) (>=|<=|<|>) 0')


def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'camoufox-build'})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def changeset(bucket, collection):
    return json.loads(
        fetch(f'{SERVER}/buckets/{bucket}/collections/{collection}/changeset?_expected=0')
    )


def checked(body, record):
    if hashlib.sha256(body).hexdigest() != record['attachment']['hash']:
        sys.exit(f'{record["id"]}: attachment hash mismatch')
    return body


def firefox_version():
    with open(UPSTREAM, encoding='utf-8') as fh:
        return re.search(r'^version=(\S+)', fh.read(), re.M).group(1)


def applies_to(record, major):
    """Evaluate the only filter these collections use. Anything else must stop
    the pin: guessing would ship a list this Firefox would not have chosen."""
    expression = record.get('filter_expression') or ''
    if not expression:
        return True
    terms = expression.split(' && ')
    if not all(VERSION_TERM.fullmatch(term) for term in terms):
        sys.exit(f'{record["id"]}: cannot evaluate filter {expression!r}')
    for term in terms:
        boundary, op = VERSION_TERM.fullmatch(term).groups()
        # X.0 is above X.0a1, and X.0 is the version a build reports.
        above = major >= int(boundary)
        if {'>=': not above, '>': not above, '<': above, '<=': above}[op]:
            return False
    return True


def subject(certificate):
    """The subject in a certificate, both in DER."""

    def value(at):
        length, start = certificate[at + 1], at + 2
        if length & 0x80:
            start += length & 0x7F
            length = int.from_bytes(certificate[at + 2:start], 'big')
        return start, start + length

    at = value(value(0)[0])[0]
    if certificate[at] == 0xA0:
        at = value(at)[1]  # the version
    for _ in range(4):
        at = value(at)[1]  # serial number, signature, issuer, validity
    return certificate[at:value(at)[1]]


def pin_security_state(attachments):
    """What RemoteSecuritySettings downloads into a stock profile, in the form
    that bundled-remote-settings.patch hands to cert_storage: the intermediate
    certificates with their subjects, and the month's full filter of revoked
    ones. Its two updates a day would soon double the 7 MB."""
    shutil.rmtree(SECURITY_STATE, ignore_errors=True)
    os.makedirs(SECURITY_STATE)
    certificates = []
    with zipfile.ZipFile(
        io.BytesIO(fetch(f'{attachments}bundles/security-state--intermediates.zip'))
    ) as bundle:
        for name in sorted(bundle.namelist()):
            if not name.endswith('.meta.json'):
                continue
            pem = checked(bundle.read(name.removesuffix('.meta.json')), json.loads(bundle.read(name)))
            der = base64.b64decode(pem.split(b'-----')[2])
            certificates.append([base64.b64encode(d).decode() for d in (der, subject(der))])
    # Not *.json: the build takes each of those here for the records of a collection.
    with open(
        os.path.join(SECURITY_STATE, 'intermediate-certificates.list'), 'w', encoding='utf-8'
    ) as fh:
        json.dump(certificates, fh, separators=(',', ':'))
    (full,) = [
        r
        for r in changeset('security-state', 'cert-revocations')['changes']
        if r['channel'] == 'default' and not r['incremental']
    ]
    with open(os.path.join(SECURITY_STATE, 'crlite.filter'), 'wb') as fh:
        fh.write(checked(fetch(attachments + full['attachment']['location']), full))
    return {'intermediates': len(certificates), 'cert-revocations': 1}


def pin():
    version = firefox_version()
    major = int(version.split('.')[0])
    attachments = json.loads(fetch(f'{SERVER}/'))['capabilities']['attachments']['base_url']
    shutil.rmtree(DUMPS, ignore_errors=True)
    os.makedirs(DUMPS)
    counts = {}
    for collection in COLLECTIONS:
        current = changeset('main', collection)
        # Attachments are megabytes per Firefox version, so only this version's
        # go in. The browser evaluates the filters of everything else itself.
        records = [
            r for r in current['changes'] if 'attachment' not in r or applies_to(r, major)
        ]
        with open(os.path.join(DUMPS, f'{collection}.json'), 'w', encoding='utf-8') as fh:
            json.dump({'data': records, 'timestamp': current['timestamp']}, fh, sort_keys=True)
        counts[collection] = len(records)
        for record in records:
            if 'attachment' not in record:
                continue
            body = checked(fetch(attachments + record['attachment']['location']), record)
            folder = os.path.join(DUMPS, collection)
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, record['id']), 'wb') as fh:
                fh.write(body)
            with open(os.path.join(folder, f'{record["id"]}.meta.json'), 'w', encoding='utf-8') as fh:
                json.dump(record, fh, sort_keys=True)
    counts |= pin_security_state(attachments)
    with open(PIN, 'w', encoding='utf-8') as fh:
        json.dump({'firefox': version, 'collections': counts}, fh, indent=2)
        fh.write('\n')
    print(counts)


if __name__ == '__main__':
    if sys.argv[1:] != ['pin']:
        sys.exit(__doc__)
    pin()

"""Cold restore a synthetic v5/Go installation into an independent empty DB."""
import asyncio
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
from urllib.parse import unquote, urlsplit

from cryptography.fernet import Fernet
import httpx

import compat
from review_check import seed


def postgres(command, url, *args):
    # Keep the DSN and password out of subprocess arguments and exceptions.
    parts = urlsplit(url)
    env = dict(os.environ, PGDATABASE=unquote(parts.path[1:]))
    for k, v in [('PGHOST', parts.hostname), ('PGPORT', parts.port),
                 ('PGUSER', parts.username), ('PGPASSWORD', parts.password)]:
        if v is not None:
            env[k] = unquote(str(v))
    executable = str(Path(os.environ['PG_BINDIR']) / command) if 'PG_BINDIR' in os.environ else command
    subprocess.run([executable, *args], env=env, check=True)


def rehearsal(folder):
    live, backup, restored = (folder / name for name in ('live', 'backup', 'restored'))
    live.mkdir()
    key = live / 'encryption.key'
    with key.open('xb') as stream:
        key.chmod(0o600)
        stream.write(Fernet.generate_key())
    (live / 'media').mkdir()
    image = b'\x89PNG\r\n\x1a\n' + secrets.token_bytes(256)
    with compat.migrated_database() as source, httpx.Client(trust_env=False) as client:
        asyncio.run(compat.fixture(source))
        cluster = asyncio.run(seed(source))
        path = '/api/work-clusters/' + cluster
        revoked_review = '/api/work-clusters/' + asyncio.run(seed(source)) + '/target-review'
        settings = '/api/settings/telegram-api'
        with compat.servers(source, str(live / 'media'), key) as (py, go):
            auth = client.post(py + '/api/auth/login', json={
                'username': 'admin' + compat.suffix, 'password': compat.password,
            })
            auth.raise_for_status()
            csrf = {'X-CSRF-Token': auth.json()['csrf_token']}
            client.put(py + settings, headers=csrf, json={'api_id': 123456, 'api_hash': secrets.token_hex(16)}).raise_for_status()
            configured = client.get(go + settings).json()
            assert configured['configured']
            worker = client.post(go + '/api/workers', headers=csrf, json={'name':'restore fixture', 'platform':'linux'})
            worker.raise_for_status()
            identity = worker.json()
            client.post(py + path + '/message-media', headers=csrf, files={'file':('fixture.png', image, 'image/png')}).raise_for_status()
            review_url = go + path + '/target-review'
            review = client.get(review_url).json()
            client.put(review_url, headers=csrf, json={'approved':True, 'review_token':review['review_token']}).raise_for_status()

            previous = client.get(go + revoked_review).json()
            for approve in (True, False):
                client.put(go + revoked_review, headers=csrf, json={
                    'approved': approve, 'review_token': previous['review_token'],
                }).raise_for_status()

        # A rotated keyring must also open values encrypted with its previous key.
        key.write_bytes(Fernet.generate_key() + b'\n' + key.read_bytes())
        # Both API processes are stopped. The generated fixtures have no external writers.
        shutil.copytree(live, backup)
        dump = backup / 'database.dump'
        postgres('pg_dump', source, '--format=custom', '--file', str(dump))
        with compat.empty_database() as target:
            postgres('pg_restore', target, '--exit-on-error', '--no-owner', '--dbname', urlsplit(target).path[1:], str(dump))
            shutil.copytree(backup / 'media', restored / 'media')
            shutil.copy2(backup / key.name, restored / key.name)
            with compat.servers(target, str(restored / 'media'), restored / key.name) as (py, go):
                for host in (go, py):
                    view = client.get(host + '/api/auth/me')
                    assert view.status_code == 200 and view.json()['user']['id'] == auth.json()['user']['id']
                    assert compat.normalize(client.get(host + settings).json()) == compat.normalize(configured)
                    media = client.get(host + path + '/message-media')
                    assert media.status_code == 200 and media.content == image
                    view = client.get(host + '/api/workers/' + identity['id'])
                    assert view.status_code == 200 and 'credential' not in view.json()
                    access = client.get(host + '/api/worker/v1/cluster-media/' + identity['id'],
                                        headers={'Authorization':'Bearer ' + identity['credential']})
                    assert access.status_code == 404 and access.json()['error']['code'] == 'not_found'
                assert client.get(go + path + '/target-review').json()['approved'] is True
                assert client.get(go + revoked_review).json()['approved'] is False


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='devyn-restore-fixture-') as directory:
        rehearsal(Path(directory))
    print('PASS cold restore into a new DB and directory: session, worker, encrypted setting, media, target review')

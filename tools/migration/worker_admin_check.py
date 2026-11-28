"""Verify administrative worker changes across Go and the v5 companion."""
import uuid

import httpx


def check(client, go, py, auth, role):
    csrf = {'X-CSRF-Token': auth['csrf_token']}
    collection = '/api/workers'
    name = 'İstanbul fixture ' + uuid.uuid4().hex
    body = {'name': name, 'platform': 'linux'}
    if role == 'operator':
        path = collection + '/' + str(uuid.uuid4())
        for method, route, data in [
            ('POST', collection, body), ('PATCH', path, {'name': name}),
            ('POST', path + '/rotate-credential', {}), ('POST', path + '/revoke', {}),
        ]:
            assert client.request(method, go + route, headers=csrf, json=data).status_code == 403, route
        return

    assert client.post(go + collection, json=body).status_code == 403
    assert client.post(go + collection, headers=csrf, json={**body, 'platform': 'unknown'}).status_code == 422
    created = client.post(go + collection, headers=csrf, json=body)
    assert created.status_code == 201, created.status_code
    record = created.json()
    first = record.pop('credential')
    path = collection + '/' + record['id']
    assert record['name'] == name and record['status'] == 'offline'
    for host in (go, py):
        view = client.get(host + path).json()
        assert view.keys() == record.keys()
        assert not {'credential_hash', 'previous_credential_hash', 'credential'} & view.keys()
    duplicate = {**body, 'name': name.lower()}
    for host in (py, go):
        assert client.post(host + collection, headers=csrf, json=duplicate).status_code == 409
        matches = client.get(host + collection, params={'q': name.lower()}).json()
        assert matches['total'] == 1 and matches['items'][0]['id'] == record['id']
    edit = {'name': '  renamed   ' + name, 'resource_reporting_enabled': False}
    changed = client.patch(go + path, headers=csrf, json=edit)
    assert changed.status_code == 200
    assert changed.json()['name'] == 'renamed ' + name
    assert client.get(py + path).json()['resource_reporting_enabled'] is False
    assert client.post(go + path + '/rotate-credential', headers=csrf, json={'grace_seconds': -1}).status_code == 422

    media = '/api/worker/v1/cluster-media/' + str(uuid.uuid4())
    with httpx.Client(trust_env=False) as worker:
        def expect(token, status):
            for host in (go, py):
                response = worker.get(host + media, headers={'Authorization': 'Bearer ' + token})
                assert response.status_code == status, (host, response.status_code, status)

        def rotate(host, grace):
            result = client.post(host + path + '/rotate-credential', headers=csrf, json={'grace_seconds': grace})
            assert result.status_code == 200, result.status_code
            return result.json()['credential']

        expect(first, 404)
        second = rotate(go, 60)
        expect(first, 404)
        expect(second, 404)
        third = rotate(py, 0)
        expect(first, 401)
        expect(second, 401)
        expect(third, 404)
        final = rotate(go, 0)
        expect(third, 401)
        expect(final, 404)
        for _ in range(2):
            revoked = client.post(go + path + '/revoke', headers=csrf)
            assert revoked.status_code == 200 and revoked.json()['status'] == 'revoked'
        expect(final, 403)
        assert client.post(go + path + '/rotate-credential', headers=csrf).status_code == 409

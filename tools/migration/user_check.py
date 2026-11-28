"""Administrative account and password compatibility, using disposable users."""
import secrets

import httpx

def check(admin,go,py,auth):
    headers={'X-CSRF-Token':auth['csrf_token']}
    name='user.'+secrets.token_hex(6)
    first,second,third=[secrets.token_urlsafe(25) for _ in range(3)]
    endpoint=go+'/api/users'
    req={'username':name.upper(),'password':first,'role':'operator'}
    assert admin.post(endpoint,json=req).status_code==403
    assert admin.post(endpoint,json={**req,'password':'tiny'},headers=headers).json()['error']['code']=='weak_password'
    created=admin.post(endpoint,json=req,headers=headers)
    assert created.status_code==201,created.status_code
    created=created.json()
    assert created['username']==name and 'password_hash' not in created
    target=endpoint+'/'+created['id']
    assert admin.post(endpoint,json=req,headers=headers).json()['error']['code']=='username_taken'
    assert admin.patch(endpoint+'/'+auth['user']['id'],headers=headers,json={'is_active':False}).status_code==409
    with httpx.Client(trust_env=False) as old, httpx.Client(trust_env=False) as active:
        def login(c,url,password):return c.post(url+'/api/auth/login',json={'username':name,'password':password})
        login(old,py,first).raise_for_status()
        new=login(active,go,first)
        new.raise_for_status()
        csrf={'X-CSRF-Token':new.json()['csrf_token']}
        change=go+'/api/auth/change-password'
        assert active.post(change,json={'current_password':'wrong','new_password':second},headers=csrf).json()['error']['code']=='wrong_password'
        assert active.post(change,json={'current_password':first,'new_password':second},headers=csrf).status_code==204
        assert active.get(py+'/api/auth/me').status_code==200
        assert old.get(py+'/api/auth/me').status_code==401
        assert login(old,py,first).status_code==401
        login(old,py,second).raise_for_status()
        assert active.patch(target,json={'role':'admin'},headers=csrf).status_code==403
        assert admin.patch(target,headers=headers,json={'password':third,'unlock':True}).status_code==200
        assert active.get(go+'/api/auth/me').status_code==401
        login(active,py,third).raise_for_status()
        assert admin.patch(target,headers=headers,json={'is_active':False}).json()['is_active'] is False
        assert active.get(go+'/api/auth/me').status_code==401

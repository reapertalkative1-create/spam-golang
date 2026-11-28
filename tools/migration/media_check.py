"""Exercise multipart/range/delete and bidirectional v5 media compatibility."""
import asyncio
from pathlib import Path
from review_check import seed

def check(client, go, py, auth, url, root, role):
    cid=asyncio.run(seed(url))
    path=f'/api/work-clusters/{cid}/message-media'
    headers={'X-CSRF-Token':auth['csrf_token']}
    data=b'\x89PNG\r\n\x1a\n'+b'x'*400
    img={'file':('fixture.png',data,'image/png')}
    if role=='operator':
        assert client.post(go+path,files=img,headers=headers).status_code==403
        return
    assert client.post(go+path,files=img).status_code==403
    assert client.post(go+path,files={'file':('a.png',b'wrong','image/png')},headers=headers).json()['error']['code']=='invalid_media'
    for origin,other in ((py,go),(go,py)):
        response=client.post(origin+path,files=img,headers=headers)
        assert response.status_code==200,response.status_code
        assert response.json()['media_type']=='photo'
        resource=client.get(other+path)
        assert resource.status_code==200 and resource.content==data
        assert resource.headers['Content-Type']=='image/png'
    partial=client.get(go+path,headers={'Range':'bytes=8-10'})
    assert partial.status_code==206 and partial.content==data[8:11]
    assert client.get(go+'/api/worker/v1/cluster-media/'+response.json()['media_id']).status_code==401
    before=set(Path(root).iterdir())
    over=client.post(go+path,headers=headers,files={'file':('larger.png',data+b'x'*(20<<20),'image/png')})
    assert over.status_code==413 and before==set(Path(root).iterdir()),over.status_code
    assert client.get(go+path).content==data
    assert client.delete(go+path,headers=headers).json()=={'deleted':True}
    assert client.get(py+path).status_code==404
    assert not list(Path(root).iterdir())

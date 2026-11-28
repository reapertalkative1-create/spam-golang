"""Provision an isolated local PostgreSQL database. Admin password arrives over stdin."""
import asyncio
import json
import re
import sys
import asyncpg

async def provision(config: dict, admin_user: str, admin_password: str):
    name, role, password = config["db_name"], config["db_user"], config["db_password"]
    if not all(re.fullmatch(r"devyn_[0-9a-f]{12}", v) for v in (name, role)):
        raise ValueError("Invalid generated database identity")
    if not re.fullmatch(r"[0-9a-f]{64}", password):
        raise ValueError("Invalid generated database password")
    options = {"host":"127.0.0.1", "port":int(config["pg_port"]), "timeout":10}
    admin = await asyncpg.connect(**options, user=admin_user, password=admin_password, database="postgres")
    try:
        role_exists = await admin.fetchval("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=$1)", role)
        if role_exists:
            # A retry may reuse only a role whose password matches our persisted configuration.
            check = await asyncpg.connect(**options, user=role, password=password, database="postgres")
            await check.close()
        else:
            await admin.execute(f'CREATE ROLE "{role}" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD \'{password}\'')
        owner = await admin.fetchval(
            "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=$1", name)
        if owner is not None and owner != role:
            raise ValueError("Database exists with a different owner; refusing to overwrite")
        if owner is None:
            await admin.execute(f'CREATE DATABASE "{name}" OWNER "{role}"')
        check = await asyncpg.connect(**options, user=role, password=password, database=name)
        await check.close()
    finally:
        await admin.close()

def main():
    request = json.load(sys.stdin)
    try:
        asyncio.run(provision(request["config"], request["admin_user"], request["admin_password"]))
    except Exception as exc:
        # PostgreSQL errors can contain SQL. Report only the class, never the password-bearing statement.
        print("PostgreSQL setup failed: " + type(exc).__name__, file=sys.stderr)
        return 1
    print("PostgreSQL database ready.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

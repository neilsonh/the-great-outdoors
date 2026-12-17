import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import pg from "pg";

pg.types.setTypeParser(pg.types.builtins.INT8, (value) => Number(value));
pg.types.setTypeParser(pg.types.builtins.NUMERIC, (value) => Number(value));

export function rootEnv(path = join(process.cwd(), "..", ".env")): Record<string, string> {
  if (!existsSync(path)) return {};
  return Object.fromEntries(
    readFileSync(path, "utf8")
      .split("\n")
      .filter((line) => line.includes("="))
      .map((line) => [line.slice(0, line.indexOf("=")).trim(), line.slice(line.indexOf("=") + 1).trim()])
      .filter(([key, value]) => key && value),
  );
}

export function databaseUrl(env: Record<string, string | undefined> = process.env, root = rootEnv()) {
  if (env.GREAT_OUTDOORS_DB) return env.GREAT_OUTDOORS_DB;
  const user = root.POSTGRES_USER ?? "outdoors";
  const password = root.POSTGRES_PASSWORD ?? "";
  const name = root.POSTGRES_DB ?? "outdoors";
  const port = root.POSTGRES_PORT ?? "5434";
  return `postgresql://${user}:${encodeURIComponent(password)}@127.0.0.1:${port}/${name}`;
}

const globalPool = globalThis as unknown as { greatOutdoorsPool?: pg.Pool };

export function database() {
  globalPool.greatOutdoorsPool ??= new pg.Pool({
    connectionString: databaseUrl(),
    max: 8,
    options: "-c default_transaction_read_only=on -c statement_timeout=15000",
  });
  return globalPool.greatOutdoorsPool;
}

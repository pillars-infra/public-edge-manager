import { DurableObject } from "cloudflare:workers";
import entry from "./entry.mjs";
export default entry;

// One object per host/prefix and policy generation. No await between read and CAS.
export class BindingState extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS current (id INTEGER PRIMARY KEY CHECK(id=1), revision TEXT, config TEXT)");
  }
  get(baseline) {
    const [row] = this.sql.exec("SELECT revision,config FROM current").toArray();
    if (row) return {revision:row.revision, config:JSON.parse(row.config)};
    return this.#save(baseline);
  }
  #save(config) {
    const revision = crypto.randomUUID();
    this.sql.exec("INSERT OR REPLACE INTO current VALUES (1,?,?)",revision,JSON.stringify(config));
    return {revision,config};
  }
  put(expected, config) {
    const [row] = this.sql.exec("SELECT revision FROM current").toArray();
    return row?.revision === expected ? this.#save(config) : null;
  }
}

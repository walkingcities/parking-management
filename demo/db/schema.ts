import { sqliteTable, text, integer, index } from "drizzle-orm/sqlite-core";
export const demos = sqliteTable(
  "demo_sessions",
  {
    id: text("id").primaryKey(),
    expires: integer("expires").notNull(),
    version: integer("version").notNull(),
    state: text("state").notNull(),
  },
  (t) => [index("demo_expiry").on(t.expires)],
);

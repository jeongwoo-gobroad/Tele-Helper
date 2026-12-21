import { sqliteTable, text, integer } from "drizzle-orm/sqlite-core";

export const mailbox = sqliteTable("mailbox", {
  key: text("key").primaryKey(),
  expires: integer("expires").notNull(),
  value: text("value").notNull(),
});

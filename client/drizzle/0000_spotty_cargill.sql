CREATE TABLE `mailbox` (
	`key` text PRIMARY KEY NOT NULL,
	`expires` integer NOT NULL,
	`value` text NOT NULL
);

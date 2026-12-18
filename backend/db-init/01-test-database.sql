-- Runs once, when the PostgreSQL container first creates its data folder.
-- Creates the separate database the tests use, so tests never touch app data.
CREATE DATABASE desiplate_test OWNER desiplate;

# Mini Relational Database Engine from Scratch
**Domain:** Databases · **Tier:** Harder  
**Estimated build time:** 6–10 weeks

## What it is
A minimal but real relational database engine built from the ground up. No SQLite, no ORM. Implements B-tree storage, a write-ahead log for crash recovery, a SQL parser for basic SELECT/INSERT/UPDATE/DELETE, and ACID transaction semantics.

## Why build it
One of the hardest projects on this list and one of the most impressive. Understanding how a database actually works — page layout, buffer pool, WAL, isolation levels — puts you in a tiny minority of engineers. Every systems interview question becomes trivial after this.

## Core features
- Page-based storage with fixed-size pages (4KB)
- B-tree index structure for fast lookups
- Write-ahead log (WAL) for crash recovery and durability
- Buffer pool manager (LRU eviction)
- Basic SQL parser: SELECT, INSERT, UPDATE, DELETE, CREATE TABLE
- Transaction support: BEGIN, COMMIT, ROLLBACK
- Isolation: read committed at minimum
- CLI interface for running queries

## Tech stack
Python · file I/O · no external DB libraries

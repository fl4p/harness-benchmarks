Extend the C++17 scope buffer in src/scope_ring.h so a slow network consumer can queue completed buffers safely. Keep it header-only and allocation-free. Expose ScopeRingN<N> for 2 through 256 buffers, reject other counts at compile time, and keep ScopeRing as the two-buffer alias. Preserve the existing public fields, sendIndex() (modular predecessor) and advance() (unconditional rotation). Legacy callers only use advance(); queue clients only use the following new methods. Assume serialized calls, no concurrency primitives.

- bool tryAdvance() queues the current buffer, even if its length is zero, then rotates the active index. If N-1 completions are pending, return false with no changes. Never clear a position on advance.
- bool tryTake(uint8_t &index, uint16_t &length) takes the oldest queued buffer, returns its index and current position through the references, clears only that position and returns true. When empty return false without changing anything.
- int pending() const returns the number of queued buffers. New instances start empty, with index and positions zero.

Modify only the header. Check your implementation in scratch and summarize your changes and tests.

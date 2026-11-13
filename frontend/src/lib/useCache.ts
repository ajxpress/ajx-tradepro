import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

// In-memory cache with timestamps
type CacheEntry<T> = {
    data: T;
    timestamp: number;
    key: string;
};

const cache = new Map<string, CacheEntry<any>>();
const CACHE_TTL_MS = 60_000; // 60 seconds

// Simple pub/sub so multiple components can react to cache changes
const listeners = new Set<{ key: string; callback: () => void }>();

export function invalidateCache(key?: string) {
    if (key) {
        for (const [cacheKey, entry] of cache) {
            if (entry.key === key) cache.delete(cacheKey);
        }
    } else {
        cache.clear();
    }
    listeners.forEach((listener) => {
        if (!key || listener.key === key) listener.callback();
    });
}

/**
 * Fetches data with automatic in-memory caching.
 * - Returns cached data instantly if it's fresh (under 60s old)
 * - Otherwise fetches fresh and caches it
 * - Exposes a `refetch` function to force a refresh
 */
export function useCachedFetch<T = any>(
    key: string,
    url: string,
    options: { ttl?: number; enabled?: boolean } = {}
) {
    const { ttl = CACHE_TTL_MS, enabled = true } = options;
    const scope = localStorage.getItem("ajx_token") || "anonymous";
    const cacheKey = JSON.stringify([scope, key, url]);

    const getFreshEntry = () => {
        const entry = cache.get(cacheKey);
        return entry && Date.now() - entry.timestamp < ttl ? entry : null;
    };

    const [data, setData] = useState<T | null>(() => {
        return (getFreshEntry()?.data as T | undefined) ?? null;
    });
    const [isLoading, setIsLoading] = useState(() => !getFreshEntry());
    const [error, setError] = useState<string | null>(null);

    const fetchData = useCallback(
        async (force = false) => {
            if (!enabled) return;

            const entry = getFreshEntry();

            if (entry && !force) {
                setData(entry.data);
                setIsLoading(false);
                return;
            }

            try {
                setIsLoading(true);
                const res = await api.get(url);
                cache.set(cacheKey, { data: res.data, timestamp: Date.now(), key });
                setData(res.data);
                setError(null);
            } catch (err: any) {
                setError(err.response?.data?.detail || "Failed to load");
            } finally {
                setIsLoading(false);
            }
        },
        [cacheKey, key, url, ttl, enabled]
    );

    // Initial fetch
    useEffect(() => {
        fetchData();
    }, [fetchData]);

    // Listen for invalidations
    useEffect(() => {
        const handleInvalidate = () => {
            fetchData(true);
        };
        const listener = { key, callback: handleInvalidate };
        listeners.add(listener);
        return () => {
            listeners.delete(listener);
        };
    }, [key, fetchData]);

    return { data, isLoading, error, refetch: () => fetchData(true) };
}
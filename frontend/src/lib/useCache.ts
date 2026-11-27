
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";

type CacheEntry<T = any> = {
    data: T;
    timestamp: number;
    key: string;
};

type CacheListener = {
    key: string;
    callback: () => void;
};

const cache = new Map<string, CacheEntry>();
const inFlight = new Map<string, Promise<any>>();
const listeners = new Set<CacheListener>();

const CACHE_TTL_MS = 60_000;

function getTokenScope() {
    try {
        return localStorage.getItem("ajx_token") || "anonymous";
    } catch {
        return "anonymous";
    }
}

export function invalidateCache(key?: string) {
    if (key) {
        for (const [cacheKey, entry] of cache) {
            if (entry.key === key) {
                cache.delete(cacheKey);
            }
        }
    } else {
        cache.clear();
    }

    listeners.forEach((listener) => {
        if (!key || listener.key === key) {
            listener.callback();
        }
    });
}

export function useCachedFetch<T = any>(
    key: string,
    url: string,
    options: { ttl?: number; enabled?: boolean } = {}
) {
    const { ttl = CACHE_TTL_MS, enabled = true } = options;

    const cacheKey = useMemo(
        () => JSON.stringify([getTokenScope(), key, url]),
        [key, url]
    );

    const getEntry = useCallback(() => {
        return cache.get(cacheKey) as CacheEntry<T> | undefined;
    }, [cacheKey]);

    const [data, setData] = useState<T | null>(
        () => getEntry()?.data ?? null
    );

    const [isLoading, setIsLoading] = useState(
        () => !getEntry()
    );

    const [error, setError] = useState<string | null>(null);

    const fetchData = useCallback(
        async (force = false) => {
            if (!enabled) return;

            const entry = getEntry();

            // Keep fresh cached data without another request.
            if (entry && Date.now() - entry.timestamp < ttl && !force) {
                setData(entry.data);
                setIsLoading(false);
                setError(null);
                return;
            }

            // Show existing data while refreshing.
            if (!entry) {
                setIsLoading(true);
            }

            try {
                let request = inFlight.get(cacheKey);

                if (!request) {
                    request = api.get(url).then((res) => {
                        const result: CacheEntry<T> = {
                            data: res.data,
                            timestamp: Date.now(),
                            key,
                        };

                        cache.set(cacheKey, result);
                        return result.data;
                    });

                    inFlight.set(cacheKey, request);
                }

                const result = await request as T;

                setData(result);
                setError(null);
            } catch (err: any) {
                setError(
                    err.response?.data?.detail || "Failed to load data"
                );
            } finally {
                inFlight.delete(cacheKey);
                setIsLoading(false);
            }
        },
        [cacheKey, key, url, ttl, enabled, getEntry]
    );

    useEffect(() => {
        if (!enabled) return;

        const entry = getEntry();

        if (entry) {
            setData(entry.data);
            setIsLoading(false);
        }

        fetchData();
    }, [fetchData, getEntry, enabled]);

    useEffect(() => {
        const listener: CacheListener = {
            key,
            callback: () => {
                fetchData(true);
            },
        };

        listeners.add(listener);

        return () => {
            listeners.delete(listener);
        };
    }, [key, fetchData]);

    const refetch = useCallback(() => {
        return fetchData(true);
    }, [fetchData]);

    return {
        data,
        isLoading,
        error,
        refetch,
    };
}

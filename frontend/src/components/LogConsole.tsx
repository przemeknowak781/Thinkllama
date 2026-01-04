/**
 * LogConsole component - real-time log stream for a task
 */

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Terminal, AlertCircle, Info, Bug, Activity } from 'lucide-react';
import type { LogEntry, LogLevel } from '../types';

interface LogConsoleProps {
    logs: LogEntry[];
}

const levelStyles: Record<LogLevel, { bg: string; text: string; icon: React.ReactNode }> = {
    debug: { bg: 'bg-gray-700/50', text: 'text-gray-200', icon: <Activity size={14} /> },
    info: { bg: 'bg-blue-600/20', text: 'text-blue-200', icon: <Info size={14} /> },
    warning: { bg: 'bg-yellow-600/20', text: 'text-yellow-200', icon: <AlertCircle size={14} /> },
    error: { bg: 'bg-red-600/20', text: 'text-red-200', icon: <Bug size={14} /> },
};

export function LogConsole({ logs }: LogConsoleProps) {
    const bottomRef = useRef<HTMLDivElement | null>(null);
    const [levelFilter, setLevelFilter] = useState<'all' | LogLevel>('all');
    const [autoScroll, setAutoScroll] = useState(true);

    const sortedLogs = useMemo(
        () => [...logs].sort((a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime()),
        [logs]
    );

    const filteredLogs = useMemo(() => {
        if (levelFilter === 'all') return sortedLogs;
        return sortedLogs.filter((log) => log.level === levelFilter);
    }, [sortedLogs, levelFilter]);

    useEffect(() => {
        if (autoScroll) {
            bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
        }
    }, [sortedLogs, autoScroll]);

    return (
        <div className="bg-dark-800 rounded-lg border border-dark-600 h-full flex flex-col">
            <div className="flex items-center gap-2 p-4 border-b border-dark-600">
                <Terminal size={20} className="text-accent-primary" />
                <div className="flex-1">
                    <h3 className="text-lg font-semibold text-gray-100">Logi systemowe</h3>
                    <p className="text-xs text-gray-500">Pełny strumień zdarzeń agentów i silnika</p>
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-300">
                    <select
                        value={levelFilter}
                        onChange={(e) => setLevelFilter(e.target.value as any)}
                        className="bg-dark-700 border border-dark-500 rounded px-2 py-1"
                    >
                        <option value="all">all</option>
                        <option value="debug">debug</option>
                        <option value="info">info</option>
                        <option value="warning">warning</option>
                        <option value="error">error</option>
                    </select>
                    <label className="flex items-center gap-1 cursor-pointer select-none">
                        <input
                            type="checkbox"
                            checked={autoScroll}
                            onChange={(e) => setAutoScroll(e.target.checked)}
                            className="accent-accent-primary"
                        />
                        auto-scroll
                    </label>
                </div>
            </div>

            <div className="flex-1 overflow-y-auto p-3 space-y-2 text-sm">
                {filteredLogs.length === 0 && (
                    <div className="text-gray-500 text-center py-6">Brak logów dla bieżącej sesji.</div>
                )}

                {filteredLogs.map((log) => {
                    const style = levelStyles[log.level] || levelStyles.info;
                    return (
                        <div
                            key={log.log_id}
                            className="border border-dark-600 rounded-md p-3 bg-dark-900/60 shadow-sm"
                        >
                            <div className="flex items-center gap-2">
                                <span
                                    className={`inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded ${style.bg} ${style.text}`}
                                >
                                    {style.icon}
                                    {log.level.toUpperCase()}
                                </span>
                                <span className="text-xs text-gray-400">
                                    {new Date(log.timestamp).toLocaleTimeString()}
                                </span>
                                <span className="text-xs text-gray-500">[{log.source}]</span>
                            </div>
                            <div className="text-gray-100 mt-1 leading-snug break-words">{log.message}</div>
                            {log.data && Object.keys(log.data).length > 0 && (
                                <pre className="mt-2 text-xs text-gray-300 bg-dark-700/70 rounded p-2 overflow-auto">
                                    {JSON.stringify(log.data, null, 2)}
                                </pre>
                            )}
                        </div>
                    );
                })}
                <div ref={bottomRef} />
            </div>
        </div>
    );
}

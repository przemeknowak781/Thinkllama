/**
 * ControlPanel component - task execution controls
 */

import { Play, Pause, Square, Loader } from 'lucide-react';
import type { TaskStatus } from '../types';

interface ControlPanelProps {
    status: TaskStatus;
    onPause: () => void;
    onResume: () => void;
    disabled?: boolean;
}

export function ControlPanel({ status, onPause, onResume, disabled }: ControlPanelProps) {
    const canPause = status === 'running';
    const canResume = status === 'paused';

    return (
        <div className="bg-dark-800 rounded-lg p-4 border border-dark-600">
            <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                    <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-gray-300">Status:</span>
                        <StatusBadge status={status} />
                    </div>
                </div>

                <div className="flex items-center gap-2">
                    {canPause && (
                        <button
                            onClick={onPause}
                            disabled={disabled}
                            className="flex items-center gap-2 px-4 py-2 bg-accent-warning hover:bg-accent-warning/90 disabled:bg-dark-600 disabled:text-gray-500 text-white rounded-lg font-medium transition-colors"
                        >
                            <Pause size={16} />
                            Wstrzymaj
                        </button>
                    )}

                    {canResume && (
                        <button
                            onClick={onResume}
                            disabled={disabled}
                            className="flex items-center gap-2 px-4 py-2 bg-accent-success hover:bg-accent-success/90 disabled:bg-dark-600 disabled:text-gray-500 text-white rounded-lg font-medium transition-colors"
                        >
                            <Play size={16} />
                            Wznów
                        </button>
                    )}
                </div>
            </div>
        </div>
    );
}

function StatusBadge({ status }: { status: TaskStatus }) {
    const configs = {
        pending: {
            color: 'bg-gray-500/20 text-gray-400 border-gray-500/30',
            icon: Square,
            label: 'Oczekuje',
        },
        running: {
            color: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
            icon: Loader,
            label: 'Działa',
            animate: true,
        },
        paused: {
            color: 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30',
            icon: Pause,
            label: 'Wstrzymany',
        },
        completed: {
            color: 'bg-green-500/20 text-green-400 border-green-500/30',
            icon: Play,
            label: 'Zakończony',
        },
        failed: {
            color: 'bg-red-500/20 text-red-400 border-red-500/30',
            icon: Square,
            label: 'Błąd',
        },
    };

    const config = configs[status];
    const Icon = config.icon;

    return (
        <span
            className={`flex items-center gap-1.5 px-3 py-1 rounded-full border text-sm font-medium ${config.color}`}
        >
            <Icon size={14} className={'animate' in config && config.animate ? 'animate-spin' : ''} />
            {config.label}
        </span>
    );
}

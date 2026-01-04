/**
 * AgentMonitor component - real-time agent activity monitoring
 */

import { Brain, Code, CheckCircle, Activity, Bug } from 'lucide-react';
import type { ReasoningStep } from '../types';

interface AgentMonitorProps {
    steps: ReasoningStep[];
}

const AGENT_ICONS = {
    orchestrator: Brain,
    coder: Code,
    verifier: CheckCircle,
    tester: Bug,
};

const AGENT_COLORS = {
    orchestrator: 'text-purple-400 bg-purple-400/10 border-purple-400/30',
    coder: 'text-blue-400 bg-blue-400/10 border-blue-400/30',
    verifier: 'text-green-400 bg-green-400/10 border-green-400/30',
    tester: 'text-amber-400 bg-amber-400/10 border-amber-400/30',
};

export function AgentMonitor({ steps }: AgentMonitorProps) {
    const latestSteps = steps.slice(-3).reverse();

    return (
        <div className="bg-dark-800 rounded-lg p-4 border border-dark-600">
            <div className="flex items-center gap-2 mb-4">
                <Activity size={20} className="text-accent-primary" />
                <h3 className="text-lg font-semibold text-gray-100">Monitor Agentów</h3>
            </div>

            <div className="space-y-3">
                {latestSteps.length === 0 ? (
                    <div className="text-center py-8 text-gray-500">
                        Oczekiwanie na rozpoczęcie procesu...
                    </div>
                ) : (
                    latestSteps.map((step) => {
                        const Icon = AGENT_ICONS[step.agent_type];
                        const colorClass = AGENT_COLORS[step.agent_type];

                        return (
                            <div
                                key={step.step_id}
                                className={`p-3 rounded-lg border ${colorClass} ${step.status === 'in_progress' ? 'animate-pulse-slow' : ''
                                    }`}
                            >
                                <div className="flex items-start gap-3">
                                    <Icon size={20} className="mt-0.5 flex-shrink-0" />
                                    <div className="flex-1 min-w-0">
                                        <div className="flex items-center justify-between mb-1">
                                            <span className="text-sm font-medium capitalize">
                                                {step.agent_type}
                                            </span>
                                            <span className="text-xs text-gray-500">
                                                {step.duration_ms ? `${step.duration_ms}ms` : 'Processing...'}
                                            </span>
                                        </div>
                                        <p className="text-xs text-gray-400 truncate">
                                            {step.input_prompt.length > 100
                                                ? step.input_prompt.substring(0, 100) + '...'
                                                : step.input_prompt}
                                        </p>
                                        {step.output && (
                                            <p className="text-xs text-gray-500 mt-1 truncate">
                                                → {step.output.substring(0, 80)}...
                                            </p>
                                        )}
                                    </div>
                                </div>
                            </div>
                        );
                    })
                )}
            </div>
        </div>
    );
}

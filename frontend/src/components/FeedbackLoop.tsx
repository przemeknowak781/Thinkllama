/**
 * FeedbackLoop component - visualize iteration feedback loop
 */

import { RotateCw, CheckCircle2, XCircle, AlertTriangle, Bug } from 'lucide-react';
import type { FeedbackLoop } from '../types';

interface FeedbackLoopProps {
    loops: FeedbackLoop[];
    currentIteration: number;
}

export function FeedbackLoopViewer({ loops, currentIteration }: FeedbackLoopProps) {
    return (
        <div className="bg-dark-800 rounded-lg p-4 border border-dark-600">
            <div className="flex items-center gap-2 mb-4">
                <RotateCw size={20} className="text-accent-primary" />
                <h3 className="text-lg font-semibold text-gray-100">Pętla Sprzężenia Zwrotnego</h3>
                {currentIteration > 0 && (
                    <span className="px-2 py-1 text-xs bg-accent-primary/20 text-accent-primary rounded">
                        Iteracja {currentIteration}
                    </span>
                )}
            </div>

            <div className="space-y-3">
                {loops.length === 0 ? (
                    <div className="text-center py-8 text-gray-500">
                        Pętla feedback rozpocznie się po wygenerowaniu pierwszego kodu
                    </div>
                ) : (
                    loops.map((loop, index) => {
                        const isLatest = index === loops.length - 1;
                        const score = loop.verification.score;
                        const passed = loop.verification.passed;

                        return (
                            <div
                                key={loop.iteration}
                                className={`p-4 rounded-lg border ${isLatest ? 'border-accent-primary bg-accent-primary/5' : 'border-dark-600'
                                    } ${isLatest ? 'animate-glow' : ''}`}
                            >
                                <div className="flex items-center justify-between mb-3">
                                    <span className="text-sm font-medium text-gray-300">
                                        Iteracja {loop.iteration}
                                    </span>
                                    <div className="flex items-center gap-2">
                                        {passed ? (
                                            <CheckCircle2 size={16} className="text-accent-success" />
                                        ) : score > 0.5 ? (
                                            <AlertTriangle size={16} className="text-accent-warning" />
                                        ) : (
                                            <XCircle size={16} className="text-accent-error" />
                                        )}
                                        <span
                                            className={`text-sm font-medium ${passed
                                                    ? 'text-accent-success'
                                                    : score > 0.5
                                                        ? 'text-accent-warning'
                                                        : 'text-accent-error'
                                                }`}
                                        >
                                            {(score * 100).toFixed(0)}%
                                        </span>
                                    </div>
                                </div>

                                {loop.verification.issues.length > 0 && (
                                    <div className="mb-2">
                                        <p className="text-xs font-medium text-gray-400 mb-1">Problemy:</p>
                                        <ul className="text-xs text-gray-500 space-y-1">
                                            {loop.verification.issues.slice(0, 3).map((issue, i) => (
                                                <li key={i} className="flex items-start gap-1">
                                                    <span className="text-accent-error mt-0.5">•</span>
                                                    <span>{issue}</span>
                                                </li>
                                            ))}
                                        </ul>
                                    </div>
                                )}

                                {loop.verification.suggestions.length > 0 && (
                                    <div>
                                        <p className="text-xs font-medium text-gray-400 mb-1">Sugestie:</p>
                                        <ul className="text-xs text-gray-500 space-y-1">
                                            {loop.verification.suggestions.slice(0, 2).map((suggestion, i) => (
                                                <li key={i} className="flex items-start gap-1">
                                                    <span className="text-accent-warning mt-0.5">•</span>
                                                    <span>{suggestion}</span>
                                                </li>
                                            ))}
                                        </ul>
                                    </div>
                                )}

                                {loop.test_result && (
                                    <div className="mt-3 border-t border-dark-600 pt-2">
                                        <div className="flex items-center gap-2 text-xs text-gray-300 mb-1">
                                            <Bug size={14} className="text-amber-400" />
                                            <span>Tester</span>
                                            <span className="text-gray-500">
                                                rc={loop.test_result.return_code ?? 'n/a'} • {loop.test_result.passed ? 'passed' : 'failed'}
                                            </span>
                                        </div>
                                        {loop.test_result.stdout && (
                                            <pre className="text-[11px] text-gray-200 bg-dark-700/70 rounded p-2 overflow-x-auto mb-1">
                                                {loop.test_result.stdout}
                                            </pre>
                                        )}
                                        {loop.test_result.stderr && (
                                            <pre className="text-[11px] text-red-300 bg-dark-900/70 rounded p-2 overflow-x-auto">
                                                {loop.test_result.stderr}
                                            </pre>
                                        )}
                                        {loop.test_result.test_code && (
                                            <pre className="text-[11px] text-gray-300 bg-dark-800/60 rounded p-2 overflow-x-auto mt-2">
                                                {loop.test_result.test_code.length > 800
                                                    ? loop.test_result.test_code.slice(0, 800) + '...'
                                                    : loop.test_result.test_code}
                                            </pre>
                                        )}
                                    </div>
                                )}
                            </div>
                        );
                    })
                )}
            </div>
        </div>
    );
}

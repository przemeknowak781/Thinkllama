/**
 * TaskInput component - form to create new reasoning tasks
 */

import React, { useState } from 'react';
import { Send, Settings } from 'lucide-react';
import type { TaskRequest } from '../types';

interface TaskInputProps {
    onSubmit: (request: TaskRequest) => void;
    disabled?: boolean;
}

export function TaskInput({ onSubmit, disabled }: TaskInputProps) {
    const [description, setDescription] = useState('');
    const [showSettings, setShowSettings] = useState(false);
    const [maxIterations, setMaxIterations] = useState(5);
    const [temperature, setTemperature] = useState(0.7);

    const handleSubmit = (e: React.FormEvent) => {
        e.preventDefault();

        if (!description.trim()) return;

        onSubmit({
            description: description.trim(),
            max_iterations: maxIterations,
            temperature: temperature,
        });

        setDescription('');
    };

    return (
        <div className="bg-dark-800 rounded-lg p-4 border border-dark-600">
            <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                    <label className="block text-sm font-medium mb-2 text-gray-300">
                        Opisz zadanie programistyczne
                    </label>
                    <textarea
                        value={description}
                        onChange={(e) => setDescription(e.target.value)}
                        placeholder="np. Napisz funkcję Python do sortowania listy obiektów po dacie..."
                        className="w-full px-4 py-3 bg-dark-700 border border-dark-500 rounded-lg focus:ring-2 focus:ring-accent-primary focus:border-transparent resize-none text-gray-100 placeholder-gray-500"
                        rows={4}
                        disabled={disabled}
                    />
                </div>

                {showSettings && (
                    <div className="grid grid-cols-2 gap-4 p-4 bg-dark-700 rounded-lg border border-dark-500">
                        <div>
                            <label className="block text-sm font-medium mb-2 text-gray-300">
                                Maksymalna liczba iteracji
                            </label>
                            <input
                                type="number"
                                value={maxIterations}
                                onChange={(e) => setMaxIterations(parseInt(e.target.value))}
                                min={1}
                                max={10}
                                className="w-full px-3 py-2 bg-dark-600 border border-dark-500 rounded-lg focus:ring-2 focus:ring-accent-primary text-gray-100"
                                disabled={disabled}
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium mb-2 text-gray-300">
                                Temperature
                            </label>
                            <input
                                type="number"
                                value={temperature}
                                onChange={(e) => setTemperature(parseFloat(e.target.value))}
                                min={0}
                                max={1}
                                step={0.1}
                                className="w-full px-3 py-2 bg-dark-600 border border-dark-500 rounded-lg focus:ring-2 focus:ring-accent-primary text-gray-100"
                                disabled={disabled}
                            />
                        </div>
                    </div>
                )}

                <div className="flex items-center justify-between">
                    <button
                        type="button"
                        onClick={() => setShowSettings(!showSettings)}
                        className="flex items-center gap-2 px-4 py-2 text-sm text-gray-400 hover:text-gray-200 transition-colors"
                        disabled={disabled}
                    >
                        <Settings size={16} />
                        {showSettings ? 'Ukryj' : 'Pokaż'} ustawienia
                    </button>

                    <button
                        type="submit"
                        disabled={disabled || !description.trim()}
                        className="flex items-center gap-2 px-6 py-2 bg-accent-primary hover:bg-accent-primary/90 disabled:bg-dark-600 disabled:text-gray-500 text-white rounded-lg font-medium transition-colors"
                    >
                        <Send size={18} />
                        Rozpocznij rozumowanie
                    </button>
                </div>
            </form>
        </div>
    );
}

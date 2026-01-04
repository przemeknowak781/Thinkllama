/**
 * OutputViewer component - display generated code with syntax highlighting
 */

import Editor from '@monaco-editor/react';
import { Copy, Download, FileCode } from 'lucide-react';
import type { CodeGeneration } from '../types';

interface OutputViewerProps {
    code: CodeGeneration | null;
    testResult?: {
        passed: boolean;
        return_code?: number | null;
        stdout?: string | null;
        stderr?: string | null;
        result?: string | null;
    } | null;
}

export function OutputViewer({ code, testResult = null }: OutputViewerProps) {
    const handleCopy = () => {
        if (code) {
            navigator.clipboard.writeText(code.code);
        }
    };

    const handleDownload = () => {
        if (!code) return;

        const blob = new Blob([code.code], { type: 'text/plain' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `generated_code.${code.language}`;
        a.click();
        URL.revokeObjectURL(url);
    };

    return (
        <div className="bg-dark-800 rounded-lg border border-dark-600 flex flex-col h-full">
            <div className="flex items-center justify-between p-4 border-b border-dark-600">
                <div className="flex items-center gap-2">
                    <FileCode size={20} className="text-accent-primary" />
                    <h3 className="text-lg font-semibold text-gray-100">Generated Code</h3>
                    {code && (
                        <span className="px-2 py-1 text-xs bg-dark-600 text-gray-400 rounded">
                            {code.language}
                        </span>
                    )}
                </div>

                {code && (
                    <div className="flex items-center gap-2">
                        <button
                            onClick={handleCopy}
                            className="p-2 hover:bg-dark-700 rounded-lg transition-colors text-gray-400 hover:text-gray-200"
                            title="Copy to clipboard"
                        >
                            <Copy size={18} />
                        </button>
                        <button
                            onClick={handleDownload}
                            className="p-2 hover:bg-dark-700 rounded-lg transition-colors text-gray-400 hover:text-gray-200"
                            title="Download file"
                        >
                            <Download size={18} />
                        </button>
                    </div>
                )}
            </div>

            <div className="flex-1 overflow-hidden">
                {code ? (
                    <Editor
                        height="100%"
                        language={code.language}
                        value={code.code}
                        theme="vs-dark"
                        options={{
                            readOnly: true,
                            minimap: { enabled: false },
                            fontSize: 14,
                            lineNumbers: 'on',
                            scrollBeyondLastLine: false,
                            wordWrap: 'on',
                        }}
                    />
                ) : (
                    <div className="flex items-center justify-center h-full text-gray-500">
                        <div className="text-center">
                            <FileCode size={48} className="mx-auto mb-4 opacity-50" />
                            <p>Code will appear here after generation</p>
                        </div>
                    </div>
                )}
            </div>

            {code?.explanation && (
                <div className="p-4 border-t border-dark-600 bg-dark-700">
                    <p className="text-sm text-gray-400">
                        <span className="font-medium text-gray-300">Explanation:</span> {code.explanation}
                    </p>
                </div>
            )}

            {testResult && (
                <div className="p-4 border-t border-dark-600 bg-dark-900/60">
                    <div className="flex items-center justify-between text-sm text-gray-300 mb-2">
                        <span>Interpreter Output</span>
                        <span className="text-gray-500">
                            rc={testResult.return_code ?? 'n/a'} • {testResult.passed ? 'passed' : 'failed'}
                        </span>
                    </div>
                    {testResult.stdout && (
                        <pre className="text-xs text-gray-200 bg-dark-700/70 rounded p-2 overflow-x-auto mb-2">
                            {testResult.stdout}
                        </pre>
                    )}
                    {testResult.stderr && (
                        <pre className="text-xs text-red-300 bg-dark-900/70 rounded p-2 overflow-x-auto">
                            {testResult.stderr}
                        </pre>
                    )}
                    {!testResult.stdout && !testResult.stderr && (
                        <div className="text-xs text-gray-500">No output captured.</div>
                    )}
                </div>
            )}
        </div>
    );
}

import { useState, useRef, useCallback } from "react";
import type React from "react";

// ShadCN UI & Lucide Icons
import { Button } from "./components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "./components/ui/select";
import { Textarea } from "./components/ui/textarea";
import { Alert, AlertDescription } from "./components/ui/alert";
import { CheckCircle, Upload, FileSpreadsheet, Download, Loader2 } from "lucide-react";
import MarkdownViewer from "./components/MarkDownViewer";
// import Chatbot from "./components/ChatBot";


// Note: For production, store your API URL in an environment variable
const API_BASE_URL = "http://127.0.0.1:5000";

// Type Definitions
interface UploadedFile {
  name: string;
  size: number;
  file: File;
}

interface AnalysisResult {
  insights: string;
  downloadUrl?: string;
}

type Step = 1 | 2 | 3 | 4;

export default function FinancialAnalysisTool() {
  const [currentStep, setCurrentStep] = useState<Step>(1);
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);
  const [availableQuarters, setAvailableQuarters] = useState<string[]>([]);
  const [selectedQuarters, setSelectedQuarters] = useState({ quarter1: "", quarter2: "" });
  const [analysisQuestions, setAnalysisQuestions] = useState("");
  const [analysisResult, setAnalysisResult] = useState<AnalysisResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [isDragOver, setIsDragOver] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);

  // --- Handlers for State Resets ---
  const resetQuarterState = () => {
    setAvailableQuarters([]);
    setSelectedQuarters({ quarter1: "", quarter2: "" });
    setAnalysisResult(null);
  };

  // --- Drag and Drop Handlers ---
  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(true);
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(false);
  }, []);

  const handleFiles = useCallback((files: FileList | null) => {
    if (!files) return;
    const excelFiles = Array.from(files).filter(
      (file) =>
        file.type === "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" ||
        file.type === "application/vnd.ms-excel" ||
        file.name.endsWith(".xlsx") ||
        file.name.endsWith(".xls")
    );

    if (excelFiles.length === 0) {
      setError("Please upload Excel files only (.xlsx or .xls)");
      return;
    }
    const newFiles: UploadedFile[] = excelFiles.map((file) => ({
      name: file.name,
      size: file.size,
      file,
    }));
    setUploadedFiles((prev) => [...prev, ...newFiles]);
    setError("");
    resetQuarterState();
    setCurrentStep(2);
  }, []);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setIsDragOver(false);
      handleFiles(e.dataTransfer.files);
    },
    [handleFiles]
  );

  const removeFile = (indexToRemove: number) => {
    setUploadedFiles((prev) => prev.filter((_, i) => i !== indexToRemove));
    resetQuarterState();
    if (uploadedFiles.length === 1) {
      setCurrentStep(1);
    }
  };

  // --- Utility Functions ---
  const formatFileSize = (bytes: number) => {
    if (bytes === 0) return "0 Bytes";
    const k = 1024;
    const sizes = ["Bytes", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${Number.parseFloat((bytes / Math.pow(k, i)).toFixed(2))} ${sizes[i]}`;
  };

  // --- API Interaction ---
  const loadAvailableQuarters = async () => {
    if (uploadedFiles.length === 0) {
      setError("Please upload at least one file first.");
      return;
    }
    setIsLoading(true);
    setError("");
    setAnalysisResult(null); // Clear previous results
    try {
      const formData = new FormData();
      formData.append("file", uploadedFiles[0].file);
      const response = await fetch(`${API_BASE_URL}/upload`, {
        method: "POST",
        body: formData,
      });
      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.error || "Failed to load quarters from the server.");
      }
      const data = await response.json();
      setAvailableQuarters(data.quarters || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "An unknown error occurred.");
      console.error(err);
    } finally {
      setIsLoading(false);
    }
  };

  const handleQuarterSelection = (quarter: string, type: "quarter1" | "quarter2") => {
    const newSelection = { ...selectedQuarters, [type]: quarter };
    setSelectedQuarters(newSelection);
    if (newSelection.quarter1 && newSelection.quarter2) {
      setTimeout(() => setCurrentStep(3), 300);
    }
  };

  const handleAnalysisSubmit = async () => {
    if (!analysisQuestions.trim() || !selectedQuarters.quarter1 || !selectedQuarters.quarter2) {
      setError("Please complete all previous steps.");
      return;
    }
    setIsLoading(true);
    setError("");
    setAnalysisResult(null); // Clear previous results before fetching new ones
    setCurrentStep(4); // Move to step 4 immediately to show loader in the right panel

    try {
      const requestData = {
        filename: uploadedFiles[0].file.name,
        quarters: [selectedQuarters.quarter1, selectedQuarters.quarter2],
        question: analysisQuestions,
      };
      const response = await fetch(`${API_BASE_URL}/analyze`, {
        method: "POST",
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(requestData),
      });
      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.error || "Failed to generate analysis.");
      }
      const data = await response.json();
      setAnalysisResult({
        insights: data.consolidated_insight || "No insights were generated.",
        downloadUrl: data.insight_file ? `${API_BASE_URL}/insights/${data.insight_file}` : undefined,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "An unknown error occurred.");
      console.error(err);
      setCurrentStep(3); // On error, revert to the previous step
    } finally {
      setIsLoading(false);
    }
  };

  const renderStepIcon = (step: Step, completedIcon: React.ReactNode) => {
    if (currentStep > step) {
      return <CheckCircle className="w-5 h-5 text-green-500" />;
    }
    return completedIcon;
  };

  return (
    <div className="h-screen flex flex-col relative justify-center items-center bg-gray-50 font-sans">
      {/* {
        analysisResult &&
        <Chatbot analysisContext={analysisResult?.insights} isVisible={true} />
      } */}
      <header className="p-4 w-full border-b bg-white">
        <div className="max-w-5xl flex items-center justify-center flex-col   mx-auto ">
          <h1 className="text-xl font-semibold text-gray-900">Financial Analysis Tool</h1>
          <p className="text-sm text-gray-600">AI-powered insights for your quarterly data</p>
        </div>
      </header>

      <div className="max-w-8xl  flex-grow grid grid-cols-1 lg:grid-cols-3 gap-4 p-4 max-h-[calc(100vh-80px)]">

        {/* Left Panel: Steps 1, 2, 3 */}
        <div className="lg:col-span-1 overflow-y-auto space-y-4 p-2">
          {/* Step 1: File Upload */}
          <Card className={`transition-all duration-300 ${currentStep >= 1 ? "ring-2 ring-blue-500" : ""}`}>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                {renderStepIcon(1, <Upload className="w-5 h-5" />)}
                Step 1: Upload Excel File
              </CardTitle>
              <CardDescription>Drag & drop or select your financial data file.</CardDescription>
            </CardHeader>
            <CardContent>
              <div
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onDrop={handleDrop}
                className={`border-2 border-dashed rounded-md p-6 text-center transition-colors ${isDragOver ? "border-blue-500 bg-blue-50" : "border-gray-300"}`}
              >
                <FileSpreadsheet className="w-10 h-10 text-gray-400 mx-auto mb-3" />
                <p className="text-sm font-medium text-gray-700 mb-2">Drag file here or click to upload</p>
                <p className="text-xs text-gray-500 mb-4">Supports .xlsx and .xls formats.</p>
                <Button onClick={() => fileInputRef.current?.click()} variant="outline" size="sm" disabled={isLoading}>
                  Choose File
                </Button>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".xlsx,.xls,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                  onChange={(e) => handleFiles(e.target.files)}
                  className="hidden"
                  disabled={isLoading}
                />
              </div>
              {uploadedFiles.length > 0 && (
                <div className="mt-4">
                  <h4 className="font-medium text-gray-700 mb-2 text-sm">Uploaded File:</h4>
                  <div className="space-y-2">
                    {uploadedFiles.map((file, index) => (
                      <div key={index} className="flex items-center justify-between p-2 bg-gray-50 rounded-md text-sm">
                        <div className="flex items-center gap-3 overflow-hidden">
                          <FileSpreadsheet className="w-5 h-5 text-green-600 flex-shrink-0" />
                          <div className="truncate">
                            <p className="font-medium text-gray-800 truncate">{file.name}</p>
                            <p className="text-xs text-gray-500">{formatFileSize(file.size)}</p>
                          </div>
                        </div>
                        <Button onClick={() => removeFile(index)} variant="ghost" size="icon" className="h-7 w-7 flex-shrink-0" disabled={isLoading}>
                          <span className="text-lg text-red-500 hover:text-red-700">×</span>
                        </Button>
                      </div>
                    ))}
                  </div>
                  <Button onClick={loadAvailableQuarters} className="w-full mt-4" disabled={isLoading || uploadedFiles.length === 0}>
                    {/* CORRECTED LOGIC: Show loader when loading and quarters aren't available yet */}
                    {isLoading && availableQuarters.length === 0 ? (<><Loader2 className="w-4 h-4 mr-2 animate-spin" /> Loading Quarters...</>) : "Load Available Quarters"}
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Step 2: Quarter Selection */}
          <Card className={`transition-all duration-300   ${currentStep >= 2 ? "ring-2 ring-blue-500" : "opacity-50"}`}>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                {renderStepIcon(2, <span className="w-5 h-5 rounded-full bg-blue-500 text-white text-xs flex items-center justify-center font-bold">2</span>)}
                Step 2: Select Quarters
              </CardTitle>
              <CardDescription>Choose two quarters to compare.</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                <Select onValueChange={(v: string) => handleQuarterSelection(v, "quarter1")} value={selectedQuarters.quarter1} disabled={currentStep < 2 || isLoading || availableQuarters.length === 0}>
                  <SelectTrigger><SelectValue placeholder="Select first quarter" /></SelectTrigger>
                  <SelectContent>
                    {availableQuarters.map((q) => (<SelectItem key={`q1-${q}`} value={q} disabled={q === selectedQuarters.quarter2}>{q}</SelectItem>))}
                  </SelectContent>
                </Select>
                <Select onValueChange={(v: string) => handleQuarterSelection(v, "quarter2")} value={selectedQuarters.quarter2} disabled={currentStep < 2 || isLoading || availableQuarters.length === 0}>
                  <SelectTrigger><SelectValue placeholder="Select second quarter" /></SelectTrigger>
                  <SelectContent>
                    {availableQuarters.map((q) => (<SelectItem key={`q2-${q}`} value={q} disabled={q === selectedQuarters.quarter1}>{q}</SelectItem>))}
                  </SelectContent>
                </Select>
              </div>
              {selectedQuarters.quarter1 && selectedQuarters.quarter2 && (
                <div className="mt-4 p-3 bg-green-50 border border-green-200 rounded-md">
                  <p className="text-sm font-medium text-green-800">
                    Comparing: <span className="font-bold">{selectedQuarters.quarter1}</span> vs <span className="font-bold">{selectedQuarters.quarter2}</span>
                  </p>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Step 3: Analysis Questions */}
          <Card className={`transition-all duration-300 ${currentStep >= 3 ? "ring-2 ring-blue-500" : "opacity-50"}`}>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                {renderStepIcon(3, <span className="w-5 h-5 rounded-full bg-blue-500 text-white text-xs flex items-center justify-center font-bold">3</span>)}
                Step 3: Ask a Question
              </CardTitle>
              <CardDescription>What would you like to know?</CardDescription>
            </CardHeader>
            <CardContent>
              <Textarea
                value={analysisQuestions}
                onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => setAnalysisQuestions(e.target.value)}
                placeholder="e.g., What are the key revenue drivers? How did operating expenses change?"
                className="min-h-[120px] mb-4"
                disabled={currentStep < 3 || isLoading}
              />
              <Button onClick={handleAnalysisSubmit} disabled={currentStep < 3 || !analysisQuestions.trim() || isLoading} className="w-full">
                {/* CORRECTED LOGIC: Show loader if loading and no results are present yet */}
                {isLoading && !analysisResult ? (<><Loader2 className="w-4 h-4 mr-2 animate-spin" /> Generating...</>) : "Generate Analysis"}
              </Button>
            </CardContent>
          </Card>
        </div>

        {/* Right Panel: Step 4 */}
        <div className="lg:col-span-2 p-2 relative ">
          <Card className={`transition-all max-h-[87vh]  duration-300 overflow-y-auto ${currentStep >= 4 ? "ring-2 ring-green-500" : "opacity-50"}`}>
            {
              analysisResult && analysisResult.downloadUrl && (
                <a href={analysisResult.downloadUrl} target="_blank" rel="noopener noreferrer" className="-top-2 ring-2 ring-green-500 rounded right-10 absolute z-40 block">
                  <Button className="w-full" variant="outline">
                    <Download className="w-4 h-4 mr-2" />
                    Download Full Report
                  </Button>
                </a>
              )}
            <CardHeader className="sticky top-0 bg-white">
              <CardTitle className="flex items-center gap-2 ">
                {renderStepIcon(4, <span className="w-5 h-5 rounded-full bg-gray-400 text-white text-xs flex items-center justify-center font-bold">4</span>)}
                Step 4: Analysis Results
              </CardTitle>
              <CardDescription>Your AI-generated financial insights.</CardDescription>
            </CardHeader>
            <CardContent>
              {error && (
                <Alert variant="destructive" className="mb-6">
                  <AlertDescription>{error}</AlertDescription>
                </Alert>
              )}
              {/* CORRECTED LOGIC: The primary loader. Shows when loading and no results are available yet. */}
              {isLoading && !analysisResult && currentStep > 2  ? (
                <div className="flex justify-center items-center py-10">
                  <Loader2 className="w-8 h-8 mr-2 animate-spin text-blue-500" />
                  <span className="text-gray-600">Loading Results...</span>
                </div>
              ) : analysisResult ? (
                <div>
                  <MarkdownViewer markdown={analysisResult.insights} />
                </div>
              ) : (
                <div className="text-center py-10 text-gray-500 h-full flex flex-col justify-center items-center">
                  <p>Complete the previous steps to view results here.</p>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
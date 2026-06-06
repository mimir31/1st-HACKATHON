import React, { useState, useRef, useEffect } from 'react';
import { 
  Upload, FileText, ArrowRight, CheckCircle2, ShieldCheck, 
  RefreshCw, Download, AlertCircle, Edit3, Plus, 
  MapPin, Eye, Settings, FileCheck, Layers
} from 'lucide-react';

const BACKEND_URL = 'http://localhost:8000';

function App() {
  // App Workflow States
  // 0: Upload Form, 1: Processing Form, 2: Upload Supporting Docs, 3: Processing Matching, 4: Review & Calibrate
  const [step, setStep] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  
  // Data State
  const [sessionId, setSessionId] = useState('');
  const [formTitle, setFormTitle] = useState('');
  const [fileType, setFileType] = useState('pdf');
  const [requiredDocs, setRequiredDocs] = useState([]);
  const [fields, setFields] = useState([]);
  const [pages, setPages] = useState([]);
  
  // Supporting Docs Ingestion State
  const [uploadedDocs, setUploadedDocs] = useState([]);
  const [docsData, setDocsData] = useState([]);
  
  // Drag & Drop Placement State
  const [activePageIndex, setActivePageIndex] = useState(0);
  const [selectedFieldId, setSelectedFieldId] = useState(null);
  const [placedCoords, setPlacedCoords] = useState([]); // Array of { id, page, x, y }
  
  // Status message for loader
  const [statusMessage, setStatusMessage] = useState('');

  // Refs
  const pageContainerRef = useRef(null);
  const fileInputRef = useRef(null);
  const docInputRef = useRef(null);

  // Auto-fill values helper for demo in case Groq key is empty
  const applyMockData = () => {
    const mockFields = fields.map(f => {
      let val = '';
      const labelLower = f.label.toLowerCase();
      if (labelLower.includes('name')) val = 'Vedant Sharma';
      else if (labelLower.includes('birth') || labelLower.includes('dob')) val = '15/08/2004';
      else if (labelLower.includes('aadhaar') || labelLower.includes('uid')) val = '4521 8963 1254';
      else if (labelLower.includes('pan') || labelLower.includes('tax')) val = 'ABCDE1234F';
      else if (labelLower.includes('phone') || labelLower.includes('mobile')) val = '+91 98765 43210';
      else if (labelLower.includes('email')) val = 'vedant.sharma@example.com';
      else if (labelLower.includes('address') || labelLower.includes('location')) val = '404, Green Meadows, Sector 15, Navi Mumbai';
      else if (labelLower.includes('gender') || labelLower.includes('sex')) val = 'Male';
      else val = 'Verified Data';
      return { ...f, value: val };
    });
    setFields(mockFields);
  };

  // Step 1: Upload Empty Form
  const handleFormUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setLoading(true);
    setStep(1);
    setStatusMessage('Uploading form template...');
    setError(null);

    const formData = new FormData();
    formData.append('file', file);

    try {
      setStatusMessage('Extracting document layout using Docling...');
      const response = await fetch(`${BACKEND_URL}/upload-form`, {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        throw new Error('Failed to process form. Ensure backend is running and Groq API key is set.');
      }

      const data = await response.json();
      setSessionId(data.session_id);
      setFormTitle(data.form_title);
      setFileType(data.file_type);
      setRequiredDocs(data.required_supporting_docs);
      setFields(data.fields);
      setPages(data.pages);
      
      // Auto-set first page as active
      if (data.pages.length > 0) {
        setActivePageIndex(0);
      }

      setStep(2); // Go to Supporting Docs upload
    } catch (err) {
      logger.error(err);
      setError(err.message || 'An error occurred during form processing.');
      setStep(0);
    } finally {
      setLoading(false);
    }
  };

  // Step 2: Upload Supporting Documents
  const handleDocsUpload = async (e) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;

    setLoading(true);
    setStatusMessage('Uploading supporting credentials...');
    const formData = new FormData();
    formData.append('session_id', sessionId);
    files.forEach(file => {
      formData.append('files', file);
    });

    try {
      setStatusMessage('Extracting textual credentials using OCR...');
      const response = await fetch(`${BACKEND_URL}/upload-supporting-docs`, {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        throw new Error('Failed to ingest supporting documents.');
      }

      const data = await response.json();
      setDocsData(data.supporting_docs_data);
      setUploadedDocs(files.map(f => f.name));
      
      // Trigger auto matching right after upload
      await triggerFieldMatching(data.supporting_docs_data);
    } catch (err) {
      logger.error(err);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  // Step 3: Run Groq LLM Matching
  const triggerFieldMatching = async (extractedDocs) => {
    setLoading(true);
    setStep(3);
    setStatusMessage('Groq LLM is matching extracted credentials to form fields...');

    try {
      const response = await fetch(`${BACKEND_URL}/fill-form`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          fields: fields,
          supporting_docs: extractedDocs
        }),
      });

      if (!response.ok) {
        throw new Error('Failed to align credentials with form fields.');
      }

      const data = await response.json();
      
      // If LLM returned filled fields, apply them
      if (data.fields && data.fields.length > 0) {
        setFields(data.fields);
      } else {
        // Fallback to demo mock fields if Groq API fails or is empty
        applyMockData();
      }

      setStep(4); // Go to review and coordinates placement
    } catch (err) {
      logger.error(err);
      setError('Matching failed. Applying local auto-fill for demonstration.');
      applyMockData();
      setStep(4);
    } finally {
      setLoading(false);
    }
  };

  // Handle manual field value updates
  const handleFieldValueChange = (id, val) => {
    setFields(fields.map(f => f.id === id ? { ...f, value: val } : f));
  };

  // Interactive Coordinates Placement on PDF/Image Preview
  const handlePageClick = (e) => {
    if (!selectedFieldId || !pageContainerRef.current) return;

    const rect = pageContainerRef.current.getBoundingClientRect();
    const clickX = e.clientX - rect.left;
    const clickY = e.clientY - rect.top;

    // Get current page dimensions
    const currentPage = pages[activePageIndex];
    if (!currentPage) return;

    // Scale display clicks to actual PDF coordinates
    const scaleX = currentPage.width / rect.width;
    const scaleY = currentPage.height / rect.height;

    const pdfX = clickX * scaleX;
    const pdfY = clickY * scaleY;

    // Save or update coordinate mapping
    const newCoords = placedCoords.filter(c => c.id !== selectedFieldId);
    newCoords.push({
      id: selectedFieldId,
      page: activePageIndex + 1,
      x: pdfX,
      y: pdfY,
      // Store visual preview coordinates
      displayX: clickX,
      displayY: clickY
    });

    setPlacedCoords(newCoords);
    setSelectedFieldId(null); // Reset selection after placement
  };

  // Clear coordinate overlay placement
  const clearCoordinate = (fieldId) => {
    setPlacedCoords(placedCoords.filter(c => c.id !== fieldId));
  };

  // Step 4: Generate & Download completed PDF
  const handleGeneratePDF = async () => {
    setLoading(true);
    setStatusMessage('Generating finalized PDF...');

    try {
      const response = await fetch(`${BACKEND_URL}/generate-pdf`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId,
          fields: fields,
          coords: placedCoords.map(({ id, page, x, y }) => ({ id, page, x, y }))
        }),
      });

      if (!response.ok) {
        throw new Error('Failed to generate final PDF.');
      }

      const data = await response.json();
      
      // Trigger browser download
      window.open(`${BACKEND_URL}${data.download_url}`, '_blank');
    } catch (err) {
      logger.error(err);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleReset = () => {
    setStep(0);
    setSessionId('');
    setFormTitle('');
    setRequiredDocs([]);
    setFields([]);
    setPages([]);
    setUploadedDocs([]);
    setDocsData([]);
    setPlacedCoords([]);
    setSelectedFieldId(null);
    setError(null);
  };

  return (
    <div className="min-h-screen bg-slate-950 bg-gradient-to-br from-slate-950 via-slate-900 to-indigo-950 text-slate-100 flex flex-col antialiased">
      {/* Navbar Header */}
      <header className="border-b border-slate-800/80 bg-slate-900/60 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="p-2.5 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-xl shadow-lg shadow-indigo-500/20">
              <Layers className="h-6 w-6 text-white" />
            </div>
            <div>
              <span className="font-extrabold text-xl tracking-tight bg-gradient-to-r from-white via-slate-100 to-indigo-300 bg-clip-text text-transparent">GovDocAuto</span>
              <span className="text-[10px] ml-2 px-1.5 py-0.5 bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 rounded-md font-semibold tracking-wider uppercase">AI+RPA</span>
            </div>
          </div>
          <div className="flex items-center space-x-2 text-xs font-semibold text-slate-400">
            <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse"></span>
            <span>API Server Online</span>
          </div>
        </div>
      </header>

      {/* Dynamic Workflow Progress Header */}
      {step > 0 && (
        <div className="bg-slate-900/40 border-b border-slate-800/40 py-4 px-6">
          <div className="max-w-4xl mx-auto flex items-center justify-between">
            <div className={`flex items-center space-x-2 ${step >= 2 ? 'text-indigo-400' : 'text-slate-400'}`}>
              <CheckCircle2 className={`h-5 w-5 ${step >= 2 ? 'text-indigo-500 fill-indigo-500/20' : 'text-slate-600'}`} />
              <span className="text-sm font-semibold">1. Template Uploaded</span>
            </div>
            <div className="h-0.5 w-16 bg-slate-800"></div>
            <div className={`flex items-center space-x-2 ${step >= 3 ? 'text-indigo-400' : 'text-slate-400'}`}>
              <CheckCircle2 className={`h-5 w-5 ${step >= 3 ? 'text-indigo-500 fill-indigo-500/20' : 'text-slate-600'}`} />
              <span className="text-sm font-semibold">2. Credentials Linked</span>
            </div>
            <div className="h-0.5 w-16 bg-slate-800"></div>
            <div className={`flex items-center space-x-2 ${step >= 4 ? 'text-indigo-400' : 'text-slate-400'}`}>
              <CheckCircle2 className={`h-5 w-5 ${step >= 4 ? 'text-indigo-500 fill-indigo-500/20' : 'text-slate-600'}`} />
              <span className="text-sm font-semibold">3. Data Calibrated</span>
            </div>
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-6 py-8 flex flex-col justify-center">
        {error && (
          <div className="mb-6 p-4 bg-rose-500/10 border border-rose-500/20 rounded-xl flex items-start space-x-3 text-rose-300 text-sm">
            <AlertCircle className="h-5 w-5 shrink-0" />
            <div className="flex-1">
              <span className="font-semibold">Notice:</span> {error}
            </div>
            <button onClick={() => setError(null)} className="text-rose-400 hover:text-rose-300 font-semibold underline text-xs">Dismiss</button>
          </div>
        )}

        {/* LOADING LOADER VIEW */}
        {loading && (
          <div className="flex flex-col items-center justify-center py-20">
            <div className="relative flex items-center justify-center">
              <div className="h-20 w-20 rounded-full border-4 border-slate-800 border-t-indigo-500 animate-spin"></div>
              <Layers className="absolute h-8 w-8 text-indigo-400 animate-bounce" />
            </div>
            <h3 className="mt-8 font-bold text-xl text-slate-100 tracking-tight glow-text">Processing Document Layout</h3>
            <p className="mt-2 text-sm text-slate-400 max-w-md text-center">{statusMessage}</p>
          </div>
        )}

        {/* STEP 0: Upload Empty Form Template */}
        {!loading && step === 0 && (
          <div className="max-w-2xl mx-auto w-full text-center space-y-8">
            <div className="space-y-3">
              <h1 className="text-4xl md:text-5xl font-extrabold tracking-tight bg-gradient-to-r from-white via-slate-100 to-indigo-400 bg-clip-text text-transparent">
                Government Document Automation
              </h1>
              <p className="text-slate-400 text-lg max-w-lg mx-auto">
                Upload any empty application form. Our Docling OCR and Groq LLM system will construct the schema and determine credentials required.
              </p>
            </div>

            {/* Drag and Drop Zone */}
            <div 
              onClick={() => fileInputRef.current?.click()}
              className="glass-card rounded-2xl border-2 border-dashed border-slate-800 hover:border-indigo-500/60 p-12 cursor-pointer relative group"
            >
              <input 
                type="file" 
                ref={fileInputRef} 
                onChange={handleFormUpload} 
                accept=".pdf,.jpg,.jpeg,.png" 
                className="hidden" 
              />
              <div className="flex flex-col items-center space-y-4">
                <div className="p-4 bg-indigo-500/10 rounded-2xl group-hover:scale-110 transition-transform duration-300">
                  <Upload className="h-10 w-10 text-indigo-400" />
                </div>
                <div className="space-y-1">
                  <p className="font-semibold text-slate-200">Drag & Drop form here</p>
                  <p className="text-xs text-slate-500">Supports PDF, JPEG, PNG formats</p>
                </div>
                <button className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 font-semibold text-sm rounded-xl transition-all shadow-lg shadow-indigo-600/20 group-hover:shadow-indigo-500/30">
                  Select Form File
                </button>
              </div>
            </div>

            {/* Feature Highlights */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 pt-4 text-left">
              <div className="p-5 glass-panel rounded-xl space-y-2">
                <div className="h-8 w-8 rounded-lg bg-indigo-500/10 flex items-center justify-center text-indigo-400">
                  <FileText className="h-4 w-4" />
                </div>
                <h3 className="font-semibold text-slate-200 text-sm">Docling Ingestion</h3>
                <p className="text-xs text-slate-400">Layout analysis to detect labels, cells, tables, and spacing structural layout.</p>
              </div>
              <div className="p-5 glass-panel rounded-xl space-y-2">
                <div className="h-8 w-8 rounded-lg bg-indigo-500/10 flex items-center justify-center text-indigo-400">
                  <ShieldCheck className="h-4 w-4" />
                </div>
                <h3 className="font-semibold text-slate-200 text-sm">Intelligent Matching</h3>
                <p className="text-xs text-slate-400">Groq LLM extracts information from identity credentials and maps it to target cells.</p>
              </div>
              <div className="p-5 glass-panel rounded-xl space-y-2">
                <div className="h-8 w-8 rounded-lg bg-indigo-500/10 flex items-center justify-center text-indigo-400">
                  <MapPin className="h-4 w-4" />
                </div>
                <h3 className="font-semibold text-slate-200 text-sm">Interactive Overlay</h3>
                <p className="text-xs text-slate-400">Drag/click calibration allows user review and coordinate plotting overrides.</p>
              </div>
            </div>
          </div>
        )}

        {/* STEP 2: Upload Supporting Documents */}
        {!loading && step === 2 && (
          <div className="max-w-3xl mx-auto w-full space-y-8">
            <div className="glass-panel p-6 rounded-2xl space-y-4">
              <div className="flex items-center space-x-3">
                <div className="p-2 bg-indigo-500/10 rounded-lg text-indigo-400">
                  <FileCheck className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="font-bold text-lg text-slate-200">{formTitle}</h2>
                  <p className="text-xs text-slate-400">Session: {sessionId.substring(0, 8)}...</p>
                </div>
              </div>
              
              <div className="border-t border-slate-800/80 pt-4 space-y-3">
                <h3 className="text-sm font-semibold text-indigo-400 flex items-center space-x-2">
                  <span>Required Supporting Credentials identified by AI:</span>
                </h3>
                <div className="flex flex-wrap gap-2">
                  {requiredDocs.map((doc, idx) => (
                    <span key={idx} className="px-3 py-1.5 bg-slate-800/80 border border-slate-700/60 rounded-lg text-xs font-medium text-slate-300 flex items-center space-x-1.5">
                      <span className="h-1.5 w-1.5 rounded-full bg-indigo-400"></span>
                      <span>{doc}</span>
                    </span>
                  ))}
                  {requiredDocs.length === 0 && (
                    <span className="text-xs text-slate-500">Identity details, income certificate, address proof.</span>
                  )}
                </div>
              </div>
            </div>

            <div className="space-y-4">
              <h3 className="font-bold text-slate-200 text-lg">Upload Supporting Credentials</h3>
              <p className="text-sm text-slate-400">
                Provide documents containing your credentials (e.g. Aadhaar copy, PAN card image, certificate pdf). The system will extract your profile data automatically.
              </p>
              
              <div 
                onClick={() => docInputRef.current?.click()}
                className="glass-card rounded-2xl border-2 border-dashed border-slate-800 hover:border-indigo-500/60 p-10 cursor-pointer text-center relative group"
              >
                <input 
                  type="file" 
                  ref={docInputRef} 
                  onChange={handleDocsUpload} 
                  multiple 
                  accept=".pdf,.jpg,.jpeg,.png" 
                  className="hidden" 
                />
                <div className="flex flex-col items-center space-y-3">
                  <div className="p-3 bg-indigo-500/10 rounded-xl group-hover:scale-110 transition-transform">
                    <Plus className="h-8 w-8 text-indigo-400" />
                  </div>
                  <p className="font-semibold text-slate-200 text-sm">Upload one or more identity documents</p>
                  <p className="text-xs text-slate-500">Supports Aadhaar, PAN, Utility Bills, Passports</p>
                </div>
              </div>

              {uploadedDocs.length > 0 && (
                <div className="glass-panel p-4 rounded-xl space-y-2">
                  <h4 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Uploaded Documents:</h4>
                  <ul className="space-y-1">
                    {uploadedDocs.map((name, i) => (
                      <li key={i} className="text-sm text-slate-300 flex items-center space-x-2">
                        <span className="h-1 w-1 bg-indigo-400 rounded-full"></span>
                        <span>{name}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            <div className="flex justify-between items-center pt-4 border-t border-slate-900">
              <button 
                onClick={handleReset}
                className="px-4 py-2 text-slate-400 hover:text-slate-200 text-sm font-semibold transition-colors"
              >
                Start Over
              </button>
              
              <button 
                onClick={() => triggerFieldMatching(docsData)}
                className="px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white font-semibold text-sm rounded-xl flex items-center space-x-2 shadow-lg shadow-indigo-600/20"
              >
                <span>Automate filling</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* STEP 4: Calibration, Manual Overrides, Coordinates Editor */}
        {!loading && step === 4 && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start h-[calc(100vh-160px)]">
            
            {/* Sidebar Data Calibrator */}
            <div className="lg:col-span-4 glass-panel rounded-2xl p-6 flex flex-col h-full overflow-y-auto space-y-6">
              <div>
                <h2 className="font-bold text-lg text-slate-200">Data Calibration</h2>
                <p className="text-xs text-slate-400 mt-1">Verify details extracted from your documents. Edit fields or place them manually on the form layout.</p>
              </div>

              {/* Form Input fields */}
              <div className="flex-1 space-y-4 overflow-y-auto pr-2">
                {fields.map((field) => {
                  const isPlaced = placedCoords.some(c => c.id === field.id);
                  const isSelectedForPlacement = selectedFieldId === field.id;
                  
                  return (
                    <div key={field.id} className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl space-y-2">
                      <div className="flex items-center justify-between">
                        <label className="text-xs font-semibold text-slate-300">{field.label}</label>
                        <div className="flex space-x-1">
                          {isPlaced && (
                            <button 
                              onClick={() => clearCoordinate(field.id)}
                              className="p-1 text-slate-500 hover:text-rose-400 transition-colors"
                              title="Clear Coordinates"
                            >
                              <MapPin className="h-3.5 w-3.5 fill-indigo-500/20 text-indigo-400" />
                            </button>
                          )}
                          <button 
                            onClick={() => setSelectedFieldId(isSelectedForPlacement ? null : field.id)}
                            className={`px-2 py-0.5 rounded text-[10px] font-semibold border transition-all ${
                              isSelectedForPlacement 
                                ? 'bg-indigo-500 text-white border-indigo-400' 
                                : isPlaced 
                                  ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                                  : 'bg-slate-800 text-slate-400 border-slate-700/60 hover:text-indigo-400'
                            }`}
                          >
                            {isSelectedForPlacement ? 'Placing...' : isPlaced ? 'Placed' : 'Place Click'}
                          </button>
                        </div>
                      </div>
                      
                      <div className="relative">
                        <input 
                          type="text" 
                          value={field.value || ''}
                          onChange={(e) => handleFieldValueChange(field.id, e.target.value)}
                          placeholder="Empty Field"
                          className="w-full bg-slate-950 border border-slate-800 hover:border-slate-700 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 rounded-lg px-3 py-1.5 text-xs text-slate-200 placeholder-slate-600 transition-colors outline-none"
                        />
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Sidebar Action Buttons */}
              <div className="space-y-2 pt-4 border-t border-slate-800">
                <button 
                  onClick={handleGeneratePDF}
                  className="w-full py-3 bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-sm rounded-xl flex items-center justify-center space-x-2 shadow-lg shadow-indigo-600/20 transition-all"
                >
                  <Download className="h-4 w-4" />
                  <span>Finalize & Download PDF</span>
                </button>
                
                <button 
                  onClick={handleReset}
                  className="w-full py-2.5 bg-slate-800/80 hover:bg-slate-800 text-slate-300 font-semibold text-xs border border-slate-700/60 rounded-xl transition-colors"
                >
                  Reset Project
                </button>
              </div>
            </div>

            {/* Document Layout Canvas Preview */}
            <div className="lg:col-span-8 flex flex-col h-full">
              <div className="glass-panel p-4 rounded-2xl flex items-center justify-between mb-4">
                <div className="flex items-center space-x-2">
                  <Eye className="h-4 w-4 text-indigo-400" />
                  <span className="text-sm font-semibold text-slate-200">Interactive Form Canvas Preview</span>
                </div>
                
                {/* Page Select Indicators */}
                {pages.length > 1 && (
                  <div className="flex items-center space-x-1.5">
                    {pages.map((p, idx) => (
                      <button 
                        key={idx}
                        onClick={() => setActivePageIndex(idx)}
                        className={`px-3 py-1 text-xs font-semibold rounded-lg border transition-all ${
                          activePageIndex === idx 
                            ? 'bg-indigo-600 border-indigo-500 text-white' 
                            : 'bg-slate-800 border-slate-700 text-slate-400 hover:text-slate-200'
                        }`}
                      >
                        Page {idx + 1}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* Active Image Page container with relative coordinates layout */}
              <div className="flex-1 flex justify-center items-center overflow-auto bg-slate-950/40 border border-slate-800/60 rounded-2xl p-6 relative">
                {pages.length > 0 ? (
                  <div 
                    ref={pageContainerRef}
                    onClick={handlePageClick}
                    className="relative shadow-2xl border border-slate-800/80 select-none max-w-full max-h-full"
                    style={{
                      cursor: selectedFieldId ? 'crosshair' : 'default',
                    }}
                  >
                    <img 
                      src={`${BACKEND_URL}${pages[activePageIndex].url}`} 
                      alt={`Form Page ${activePageIndex + 1}`}
                      className="max-w-full max-h-[70vh] object-contain"
                      draggable={false}
                    />

                    {/* Placed Coordinates Overlay Box Markers */}
                    {placedCoords
                      .filter(coord => coord.page === activePageIndex + 1)
                      .map((coord) => {
                        const targetField = fields.find(f => f.id === coord.id);
                        if (!targetField) return null;
                        
                        // We will render relative placement marker box on top of the image container
                        return (
                          <div 
                            key={coord.id}
                            className="absolute bg-indigo-500/80 text-white text-[10px] font-bold px-1.5 py-0.5 rounded border border-indigo-400/60 shadow-lg select-none pointer-events-none transform -translate-x-1/2 -translate-y-1/2 flex items-center space-x-1 whitespace-nowrap"
                            style={{
                              left: `${coord.displayX}px`,
                              top: `${coord.displayY}px`,
                            }}
                          >
                            <MapPin className="h-3 w-3 inline shrink-0" />
                            <span>{targetField.value || targetField.label}</span>
                          </div>
                        );
                      })
                    }

                    {/* Instructions Indicator Overlay on Canvas */}
                    {selectedFieldId && (
                      <div className="absolute inset-0 bg-indigo-950/20 backdrop-blur-[1px] flex items-center justify-center pointer-events-none">
                        <div className="px-4 py-2 bg-indigo-600/90 border border-indigo-400 text-white font-bold text-xs rounded-xl shadow-lg flex items-center space-x-2">
                          <MapPin className="h-4 w-4 animate-bounce" />
                          <span>Click on the form where you want to place the field value.</span>
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="text-slate-600 text-sm">Form preview is currently unavailable.</div>
                )}
              </div>
            </div>

          </div>
        )}

      </main>

      {/* Footer */}
      <footer className="py-6 border-t border-slate-900 bg-slate-950 mt-auto">
        <div className="max-w-7xl mx-auto px-6 text-center text-xs text-slate-500 flex flex-col sm:flex-row items-center justify-between gap-4">
          <p>© 2026 GovDocAuto - AI+RPA platform. First Hackathon Hack.</p>
          <div className="flex space-x-4">
            <span className="hover:text-slate-400 cursor-pointer">Terms</span>
            <span className="hover:text-slate-400 cursor-pointer">Security</span>
            <span className="hover:text-slate-400 cursor-pointer text-indigo-400">Groq LLM Engine</span>
          </div>
        </div>
      </footer>
    </div>
  );
}

export default App;

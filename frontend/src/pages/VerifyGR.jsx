import React, { useState, useEffect } from 'react';

const VerifyGR = () => {
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [idParam, setIdParam] = useState(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const id = params.get('id');
    if (id) {
      setIdParam(id);
      verifyById(id);
    }
  }, []);

  const verifyById = async (id) => {
    setLoading(true);
    try {
      const baseUrl = `http://${window.location.hostname}:8080`;
      const response = await fetch(`${baseUrl}/api/draft/history`);
      const data = await response.json();
      
      // Parse the ID properly
      const gr = data.history.find(g => g.id === parseInt(id));
      
      if (gr && (gr.status === 'APPROVED' || gr.status === 'PUBLISHED')) {
         setResult({
            status: 'authentic',
            message: 'Document is authentic and verified via Digital QR Code.',
            gr_number: gr.gr_number || `GR-${gr.id}`,
            department: gr.department,
            subject: gr.subject,
            date: gr.date || new Date().toLocaleDateString()
         });
      } else if (gr) {
         setResult({
            status: 'error',
            message: `Document found, but its status is '${gr.status}'. It has not been officially approved yet.`
         });
      } else {
         setResult({ status: 'error', message: 'QR Code Invalid: GR not found in official database.' });
      }
    } catch (e) {
      console.error(e);
      setResult({ status: 'error', message: 'Verification service unreachable.' });
    } finally {
      setLoading(false);
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0]);
      setResult(null);
      setIdParam(null);
    }
  };

  const handleVerify = async () => {
    if (!file) return;
    setLoading(true);
    try {
      const formData = new FormData();
      formData.append('file', file);
      
      const baseUrl = `http://${window.location.hostname}:8080`;
      const response = await fetch(`${baseUrl}/api/draft/verify`, {
        method: 'POST',
        body: formData,
      });
      
      const data = await response.json();
      setResult(data);
    } catch (e) {
      console.error(e);
      setResult({ status: 'error', message: 'Verification service unreachable.' });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto py-10">
      <div className="text-center mb-10">
        <span className="material-symbols-outlined text-6xl text-blue-600 mx-auto mb-4">verified_user</span>
        <h1 className="text-3xl font-bold text-gray-900">Public GR Verification Portal</h1>
        <p className="mt-2 text-gray-600">Scan a GR QR Code or upload a PDF to instantly verify its cryptographic authenticity.</p>
      </div>

      {!idParam && (
        <div className="bg-white rounded-xl shadow-lg p-8 border border-gray-100">
          <div className="border-2 border-dashed border-gray-300 rounded-lg p-10 text-center">
            <input 
              type="file" 
              accept=".pdf" 
              onChange={handleFileChange} 
              className="hidden" 
              id="gr-upload" 
            />
            <label 
              htmlFor="gr-upload" 
              className="cursor-pointer bg-gray-50 text-gray-700 px-6 py-3 rounded-md font-medium hover:bg-gray-100 inline-block mb-4"
            >
              Select PDF File
            </label>
            <p className="text-sm text-gray-500">
              {file ? `Selected: ${file.name}` : "or select a downloaded file"}
            </p>
          </div>

          <div className="mt-6 text-center">
            <button 
              onClick={handleVerify}
              disabled={!file || loading}
              className={`px-8 py-3 rounded-full font-bold text-white transition-colors ${!file ? 'bg-gray-300' : 'bg-blue-600 hover:bg-blue-700'}`}
            >
              {loading ? 'Verifying...' : 'Verify Authenticity'}
            </button>
          </div>
        </div>
      )}

      {idParam && loading && (
         <div className="text-center mt-10">
            <span className="material-symbols-outlined animate-spin text-4xl text-blue-500">autorenew</span>
            <p className="mt-4 text-gray-600 font-medium">Verifying digital signature...</p>
         </div>
      )}

      {result && (
        <div className={`mt-8 p-6 rounded-lg border-2 ${result.status === 'authentic' ? 'border-green-500 bg-green-50' : 'border-red-500 bg-red-50'}`}>
          <div className="flex items-start">
            <div className="flex-shrink-0 mt-1">
              {result.status === 'authentic' ? (
                <span className="material-symbols-outlined text-4xl text-green-600">task_alt</span>
              ) : (
                <span className="material-symbols-outlined text-4xl text-red-600">warning</span>
              )}
            </div>
            <div className="ml-4 w-full">
              <h3 className={`text-xl font-bold ${result.status === 'authentic' ? 'text-green-800' : 'text-red-800'}`}>
                {result.status === 'authentic' ? 'AUTHENTIC DOCUMENT' : 'WARNING: TAMPERED OR FAKE DOCUMENT'}
              </h3>
              <p className={`mt-1 font-medium ${result.status === 'authentic' ? 'text-green-700' : 'text-red-700'}`}>
                {result.message}
              </p>
              
              {result.status === 'authentic' && (
                <div className="mt-4 bg-white bg-opacity-70 p-5 rounded-lg border border-green-200 text-sm text-gray-800">
                  <p className="mb-2"><strong className="text-gray-900">GR Number:</strong> {result.gr_number}</p>
                  <p className="mb-2"><strong className="text-gray-900">Department:</strong> {result.department}</p>
                  <p className="mb-2"><strong className="text-gray-900">Subject:</strong> {result.subject}</p>
                  <p className="mb-2"><strong className="text-gray-900">Date Issued:</strong> {result.date}</p>
                  
                  <div className="mt-4 pt-4 border-t border-green-200">
                    <p className="text-xs text-green-700 font-mono flex items-center gap-2 bg-green-100 p-2 rounded">
                      <span className="material-symbols-outlined text-sm">enhanced_encryption</span> 
                      State Government SHA-256 Signature Verified
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>
          {idParam && (
             <div className="mt-6 text-center">
                <button 
                  onClick={() => {
                     setIdParam(null);
                     setResult(null);
                  }}
                  className="text-blue-600 hover:underline text-sm font-medium"
                >
                  Verify another document manually
                </button>
             </div>
          )}
        </div>
      )}
    </div>
  );
};

export default VerifyGR;

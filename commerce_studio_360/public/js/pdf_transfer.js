window.CommercePDF = (() => {
    const chunkSize = 4 * 1024 * 1024;
    async function request(method, args) {
        const module=['start','poll'].includes(method)?'pdf_review':'pdf_queue';
        const response = await fetch('/api/method/commerce_studio_360.' + module+'.'+method, {
            method: 'POST', credentials: 'same-origin',
            headers: {'X-Frappe-CSRF-Token': window.frappe?.csrf_token || window.csrf_token || ''},
            body: args instanceof FormData ? args : new URLSearchParams(args)
        });
        if (!response.ok) throw Error('Check PDF size, page count and access. Encrypted files need a decrypted copy.');
        return (await response.json()).message;
    }
    async function upload(file, portal, status) {
        let result = {};
        for (let offset=0; offset<file.size; offset+=chunkSize) {
            const body = new FormData();
            body.append('file',file.slice(offset,offset+chunkSize),file.name);
            for (const [key,value] of Object.entries({filename:file.name,offset,total:file.size,portal,token:result.token||''})) body.append(key,value);
            result = await request('chunk',body);
            status('Uploading PDF · '+Math.min(100,Math.floor(100*(offset+chunkSize)/file.size))+'%');
        }
        return result;
    }
    async function prepare(file_url,portal,status) {
        let info=await request('prepare',{file_url,portal});
        const token=info.token;
        const deadline=Date.now()+3600000;
        while (info.state!=='Ready') {
            if (!['Processing','Queued'].includes(info.state) || Date.now()>deadline) throw Error('PDF preview interrupted. Retry extraction or send for manual review.');
            status(info.state+' · '+info.current+' / '+info.total+' pages');
            await new Promise(resolve=>setTimeout(resolve,2000));
            info=await request('progress',{token});
        }
    }
    async function review(args) {
        const token=await request('start',args);
        const deadline=Date.now()+3600000;
        while(Date.now()<deadline){
            await new Promise(resolve=>setTimeout(resolve,1200));
            const data=await request('poll',{token});
            if(data.state==='Ready')return data.result;
            if(data.state!=='Queued')break;
        }
        throw Error('Review could not finish. Refresh the preview and check the submission status.');
    }
    return {upload,prepare,chunkSize,review};
})();

/* Timing validation ships with the editor to avoid mixed-version script loads. */
const CaptionTiming = (() => {
    function validate(cues, duration) {
        let previous=0;
        for(const c of [...cues].sort((a,b)=>a.start-b.start)) {
            if(!Number.isFinite(c.start)||!Number.isFinite(c.end)||c.start<0||c.end>duration||c.end<=c.start)
                throw Error('A caption must start before it ends and stay inside the video.');
            if(c.start<previous-.001)throw Error('Caption lines cannot overlap.');
            previous=c.end;
            let wordEnd=c.start;
            for(const w of c.words||[]) {
                if(!Number.isFinite(w.start)||!Number.isFinite(w.end)||w.start<wordEnd-.005||w.end>c.end+.005||w.end<=w.start)
                    throw Error('Word timings must run forwards, stay inside the line, and not overlap.');
                wordEnd=w.end;
            }
        }
    }
    function visualizerBars(peaks, duration, timeSec, width, height, style={}) {
        const rint = val => Math.floor(val + 0.5);
        const mode = style.visualizer_style || 'spectrum';
        const pos = style.visualizer_position || 'bottom';
        const visH = Number(style.visualizer_height ?? 18);
        const sens = Number(style.visualizer_sensitivity ?? 1.0);
        const count = mode === 'spectrum' ? 36 : mode === 'mirror' ? 40 : mode === 'pulse' ? 32 : 48;
        const pts = (Array.isArray(peaks) && peaks.length > 0) ? peaks : Array(64).fill(0.25);
        const n = pts.length;
        let maxP = 0.01;
        for (const p of pts) if (Number(p) > maxP) maxP = Number(p);
        const dur = Math.max(0.1, Number(duration || 1.0));
        const t = Math.max(0.0, Math.min(dur, Number(timeSec || 0)));
        const center = (t / dur) * (n - 1);
        const bandH = height * (visH / 100.0);
        const startX = width * 0.06;
        const usableW = width * 0.88;
        const stepX = usableW / count;
        const barW = Math.max(2.0, stepX * ((mode === 'spectrum' || mode === 'mirror') ? 0.65 : mode === 'pulse' ? 0.58 : 0.75));
        const rects = [];
        for (let i = 0; i < count; i++) {
            let level;
            if (mode === 'spectrum' || mode === 'mirror') {
                const idx0 = Math.max(0, Math.min(n - 1, rint(center)));
                const idx1 = Math.max(0, Math.min(n - 1, rint(center + (i - count / 2.0) * 0.5)));
                const idx2 = Math.max(0, Math.min(n - 1, rint(center + ((i % 7) - 3) * 1.5)));
                const p0 = Number(pts[idx0]) / maxP;
                const p1 = Number(pts[idx1]) / maxP;
                const p2 = Number(pts[idx2]) / maxP;
                const u = i / Math.max(1, count - 1);
                const arch = 0.55 + 0.45 * Math.sin(u * Math.PI);
                const ripple = 0.72 + 0.28 * Math.sin(t * (7.0 + (i % 5) * 1.3) + i * 0.65);
                const raw = (0.5 * p0 + 0.3 * p1 + 0.2 * p2) * arch * ripple * sens;
                level = p0 < 0.005 ? 0.04 : Math.min(1.0, Math.max(0.04, Math.sqrt(Math.max(0.0, raw))));
            } else if (mode === 'pulse') {
                const dist = Math.abs((i - (count - 1) / 2.0) / Math.max(1.0, (count - 1) / 2.0));
                const idx0 = Math.max(0, Math.min(n - 1, rint(center)));
                const idxD = Math.max(0, Math.min(n - 1, rint(center - dist * 4.0)));
                const p0 = Number(pts[idx0]) / maxP;
                const pd = Number(pts[idxD]) / maxP;
                const envelope = Math.pow(Math.max(0.0, 1.0 - dist * 0.82), 1.35);
                const pulseWave = 0.75 + 0.25 * Math.cos(t * 9.5 - dist * 4.2);
                const raw = (0.6 * p0 + 0.4 * pd) * envelope * pulseWave * sens;
                level = p0 < 0.005 ? 0.04 : Math.min(1.0, Math.max(0.04, Math.sqrt(Math.max(0.0, raw))));
            } else {
                const span = Math.max(8.0, n * 0.04);
                const offset = ((i / Math.max(1, count - 1)) - 0.5) * span;
                const idx = Math.max(0, Math.min(n - 1, rint(center + offset)));
                const p = Number(pts[idx]) / maxP;
                const waveMod = 0.8 + 0.2 * Math.cos(t * 8.0 + i * 0.4);
                const raw = p * waveMod * sens;
                level = p < 0.005 ? 0.04 : Math.min(1.0, Math.max(0.04, Math.sqrt(Math.max(0.0, raw))));
            }
            const x1 = rint(startX + i * stepX);
            const x2 = rint(x1 + barW);
            if (mode === 'mirror') {
                const midY = pos === 'bottom' ? (height - bandH * 0.5 - height * 0.02) : pos === 'top' ? (bandH * 0.5 + height * 0.02) : (height * 0.5);
                const gap = Math.max(2.0, bandH * 0.06);
                const halfH = Math.max(2.0, level * (bandH * 0.46));
                const uy1 = rint(midY - gap - halfH);
                const uy2 = Math.max(uy1 + 1, rint(midY - gap));
                const ly1 = rint(midY + gap);
                const ly2 = Math.max(ly1 + 1, rint(midY + gap + halfH * 0.75));
                rects.push([x1, uy1, x2, uy2], [x1, ly1, x2, ly2]);
                continue;
            }
            const bh = Math.max(2.0, level * bandH);
            let y1, y2;
            if (mode === 'waveform' || mode === 'pulse' || pos === 'center') {
                const midY = pos === 'bottom' ? (height - bandH * 0.5 - height * 0.02) : pos === 'top' ? (bandH * 0.5 + height * 0.02) : (height * 0.5);
                y1 = rint(midY - bh * 0.5);
                y2 = Math.max(y1 + 1, rint(midY + bh * 0.5));
            } else if (pos === 'top') {
                y1 = 0;
                y2 = rint(bh);
            } else {
                y1 = rint(height - bh);
                y2 = rint(height);
            }
            rects.push([x1, y1, x2, y2]);
        }
        return rects;
    }
    function detectBeats(peaks, duration) {
        if (!Array.isArray(peaks) || peaks.length < 8 || !(duration > 0)) return [];
        const n = peaks.length;
        let maxP = 0.01;
        for (const p of peaks) if (Number(p) > maxP) maxP = Number(p);
        const win = Math.max(3, Math.round(n / Math.max(4, duration * 2)));
        const beats = [];
        let lastBeat = -1;
        for (let i = 2; i < n - 2; i++) {
            const val = Number(peaks[i]);
            if (val < maxP * 0.35) continue;
            if (val < Number(peaks[i-1]) || val < Number(peaks[i+1]) || val < Number(peaks[i-2]) || val < Number(peaks[i+2])) continue;
            let sum = 0, cnt = 0;
            for (let j = Math.max(0, i - win); j <= Math.min(n - 1, i + win); j++) { sum += Number(peaks[j]); cnt++; }
            if (val > (sum / Math.max(1, cnt)) * 1.3) {
                const sec = Number(((i / (n - 1)) * duration).toFixed(3));
                if (sec - lastBeat >= 0.32) {
                    beats.push(sec);
                    lastBeat = sec;
                }
            }
        }
        return beats;
    }
    function splitSequence(sequence, total, time, loop=true) {
        const fixed=sequence.reduce((sum,c)=>sum+Math.max(0,Number(c.duration)||0),0);
        const autos=sequence.filter(c=>!(Number(c.duration)>0)).length;
        const auto=autos?Math.max(.2,total>fixed?(total-fixed)/autos:total/sequence.length):5;
        const clips=[];let t=0;
        while(t<total-.05) {
            for(const c of sequence) {
                if(t>=total-.05)break;
                const duration=Math.min(Number(c.duration)>0?Number(c.duration):auto,total-t);
                if(duration<.05)throw Error('Clip duration is too short.');
                clips.push({...c,duration});t+=duration;
                if(clips.length>30)throw Error('Splitting this repeated sequence would exceed 30 clips. Increase clip durations first.');
            }
            if(!loop||autos||!sequence.length)break;
        }
        if(clips.length && t<total-.05)clips[clips.length-1].duration+=total-t;
        t=0;
        for(let i=0;i<clips.length;i++) {
            const c=clips[i],end=t+c.duration;
            if(time>=t&&time<end) {
                const left=Number((time-t).toFixed(3)),right=Number((end-time).toFixed(3));
                if(left<.1||right<.1)throw Error('Split point must be at least 0.1 seconds from a clip boundary.');
                if(clips.length>=30)throw Error('A sequence can contain at most 30 clips.');
                clips.splice(i,1,{...c,duration:left},{...c,duration:right,source_start:(Number(c.source_start)||0)+left*(Number(c.speed)||1)});
                return clips;
            }
            t=end;
        }
        throw Error('Place the playhead inside a clip.');
    }
    function splitCaption(cue,time,newId){
        const left=JSON.parse(JSON.stringify(cue)),right=JSON.parse(JSON.stringify(cue));
        const tokens=cue.text.trim().split(/\s+/);
        if(tokens.length<2||time<=cue.start||time>=cue.end)throw Error('Choose a split inside a caption with at least two words.');
        let index=Math.max(1,Math.min(tokens.length-1,Math.round(tokens.length*(time-cue.start)/(cue.end-cue.start))));
        let cut=time;
        if(cue.words?.length===tokens.length){
            index=1;
            for(let i=1;i<cue.words.length;i++)if(Math.abs(cue.words[i].start-time)<Math.abs(cue.words[index].start-time))index=i;
            cut=cue.words[index].start;
            if(cue.words[index-1].end>cut)throw Error('Fix overlapping word timings before splitting.');
            left.words=cue.words.slice(0,index);right.words=cue.words.slice(index);
        }else{left.words=[];right.words=[];}
        left.end=cut;right.start=cut;right.id=newId;
        left.text=tokens.slice(0,index).join(' ');right.text=tokens.slice(index).join(' ');
        for(const part of [left,right])for(const tr of Object.values(part.translations||{})){tr.status='stale';tr.locked=false;tr.note='Original line split. Review and adapt this translation.';}
        return [left,right];
    }
    function mergeCaptions(left,right){
        const merged=JSON.parse(JSON.stringify(left));merged.end=right.end;merged.text=left.text+' '+right.text;
        merged.words=left.words?.length&&right.words?.length?[...left.words,...right.words]:[];
        // Combined text is kept but marked stale (empty source): it always needs review, never auto-approves.
        const languages=new Set([...Object.keys(left.translations||{}),...Object.keys(right.translations||{})]);
        merged.translations=Object.fromEntries([...languages].map(lang=>[lang,{
            text:[left.translations?.[lang]?.text,right.translations?.[lang]?.text].filter(Boolean).join(' '),
            source:'',status:'stale',locked:false,note:'Original lines merged. Review this combined translation.'}]));
        return merged;
    }
    /* Translation record contract (docs/v5-architecture.md): source = sha256(normalizeWs(cue.text)).
       The whitespace class is identical to assets/lyric_tracks.py so both sides hash the same bytes. */
    const WHITESPACE=/[ \t\n\r\f\v\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+/g;
    const TRANSLATION_STATUSES=['approved','review','stale'];
    function normalizeWs(text){return String(text??'').replace(WHITESPACE,' ').replace(/^ +| +$/g,'');}
    /** Same line apart from capitals, spaces and punctuation. Same rule as same_words in assets/lyric_tracks.py. */
    function sameWords(first,second){
        if(normalizeWs(first)===normalizeWs(second))return true;
        const words=text=>String(text??'').toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu,'');
        return Boolean(words(first))&&words(first)===words(second);
    }
    async function sourceHash(text){
        const digest=await globalThis.crypto.subtle.digest('SHA-256',new TextEncoder().encode(normalizeWs(text)));
        return Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');
    }
    /** The only writer of cue.translations records. */
    async function setCueTranslation(cue,lang,text,{status='approved',locked,note}={}){
        if(!/^[a-z]{2,3}$/.test(String(lang)))throw Error('Choose a supported translation language.');
        if(!TRANSLATION_STATUSES.includes(status))throw Error('Invalid translation review state.');
        const value=String(text??'');
        if(value.length>2000)throw Error('A translation must contain at most 2,000 characters.');
        let lineText,source;
        do{lineText=cue.text;source=await sourceHash(lineText);}while(cue.text!==lineText);
        const previous=cue.translations?.[lang]||{};
        const record={text:value.trim(),source,status,locked:Boolean(locked??previous.locked??false),
            note:String(note??previous.note??'').slice(0,500)};
        cue.translations={...(cue.translations||{}),[lang]:record};
        return record;
    }
    function translationState(cue,lang,style={}){
        const entry=cue?.translations?.[lang];
        const hasText=Boolean(entry?.text?.trim());
        const duplicate=hasText&&sameWords(entry.text,cue.text);
        return {entry,hasText,duplicate:duplicate&&entry.status==='approved',pending:hasText&&entry.status!=='approved',
            hiddenDuplicate:duplicate&&entry.status==='approved'&&style.track_mode==='both'&&style.hide_duplicate_translation!==false&&!cue.show_duplicate_translation};
    }
    function chunkCues(cues,maxWords=3,makeId){
        const limit=Math.max(1,Math.round(Number(maxWords)||3));
        const out=[];
        for(const cue of cues||[]){
            const tokens=String(cue.text||'').trim().split(/\s+/).filter(Boolean);
            if(tokens.length<=limit){out.push(JSON.parse(JSON.stringify(cue)));continue;}
            const hasWords=Array.isArray(cue.words)&&cue.words.length===tokens.length;
            const cueStart=Number(cue.start),cueEnd=Number(cue.end),totalDur=cueEnd-cueStart;
            const totalParts=Math.ceil(tokens.length/limit);
            if(!hasWords&&(totalDur/totalParts)<0.05){out.push(JSON.parse(JSON.stringify(cue)));continue;}
            const parts=[];
            let validSplit=true;
            for(let p=0,offset=0;offset<tokens.length;p++,offset+=limit){
                const part=JSON.parse(JSON.stringify(cue));
                const sliceTokens=tokens.slice(offset,offset+limit);
                part.id=p===0?cue.id:(makeId?makeId(cue,p):`${cue.id}_${p}`.slice(0,80));
                part.text=sliceTokens.join(' ');
                if(hasWords){
                    const wSlice=JSON.parse(JSON.stringify(cue.words.slice(offset,offset+sliceTokens.length)));
                    const nextWordStart=offset+sliceTokens.length<cue.words.length?Number(cue.words[offset+sliceTokens.length].start):cueEnd;
                    const s=Number(Number(wSlice[0].start).toFixed(3));
                    const rawEnd=Number(wSlice[wSlice.length-1].end);
                    const e=Number(Math.min(nextWordStart,Math.max(s+0.01,rawEnd)).toFixed(3));
                    if(!(e>s)||e>nextWordStart+0.0005){validSplit=false;break;}
                    wSlice.forEach(w=>{
                        w.start=Number(Math.max(s,Math.min(e,Number(w.start))).toFixed(3));
                        w.end=Number(Math.max(s,Math.min(e,Number(w.end))).toFixed(3));
                    });
                    if(wSlice.some((w,idx)=>!(w.end>w.start)||(idx>0&&w.start<wSlice[idx-1].end))){validSplit=false;break;}
                    part.start=s;part.end=e;part.words=wSlice;
                }else{
                    part.words=[];
                    const s=p===0?Number(cueStart.toFixed(3)):parts[parts.length-1].end;
                    const e=offset+sliceTokens.length>=tokens.length?Number(cueEnd.toFixed(3)):Number((cueStart+totalDur*((offset+sliceTokens.length)/tokens.length)).toFixed(3));
                    if(!(e>s)){validSplit=false;break;}
                    part.start=s;part.end=e;
                }
                if(totalParts>1){
                    for(const tr of Object.values(part.translations||{})){
                        tr.status='stale';tr.locked=false;tr.note='Original line chunked. Review and adapt this translation.';
                    }
                }
                parts.push(part);
            }
            if(!validSplit||!parts.length){out.push(JSON.parse(JSON.stringify(cue)));}
            else out.push(...parts);
        }
        return out;
    }
    function transformCuesText(cues,mode){
        const apply=s=>{
            const raw=String(s||'');
            if(mode==='upper')return raw.toLocaleUpperCase();
            if(mode==='lower')return raw.toLocaleLowerCase();
            if(mode==='title')return raw.replace(/\S+/g,w=>w.charAt(0).toLocaleUpperCase()+w.slice(1).toLocaleLowerCase());
            if(mode==='strip_punct')return raw.replace(/([A-Za-z\u00C0-\u024F])[.,;]+(?=\s|$)/g,'$1').replace(/[.,;]+$/g,'').replace(/\s+/g,' ').trim();
            return raw;
        };
        return (cues||[]).map(cue=>{
            const next=JSON.parse(JSON.stringify(cue));
            const transformed=apply(next.text).trim();
            if(!transformed){
                next.text=cue.text;
                next.words=JSON.parse(JSON.stringify(cue.words||[]));
                return next;
            }
            next.text=transformed;
            if(Array.isArray(next.words)){
                next.words=next.words.map(w=>({...w,text:apply(w.text).trim()})).filter(w=>w.text);
                const textTokens=next.text.trim().split(/\s+/).filter(Boolean).join(' ');
                const wordTokens=next.words.map(w=>w.text).join(' ').trim().split(/\s+/).filter(Boolean).join(' ');
                if(next.words.length&&wordTokens!==textTokens)next.words=[];
            }
            return next;
        });
    }
    function closeGapsAndFixOverlaps(cues,duration=Infinity,maxGap=0.35){
        const out=JSON.parse(JSON.stringify(cues||[])).sort((a,b)=>Number(a.start)-Number(b.start));
        const limit=Number.isFinite(Number(duration))&&Number(duration)>0?Number(duration):Infinity;
        const gapMax=Math.max(0,Number(maxGap)||0);
        for(let i=0;i<out.length;i++){
            const cur=out[i];
            cur.start=Number(Math.max(0,Math.min(limit-0.05,Number(cur.start)||0)).toFixed(3));
            cur.end=Number(Math.min(limit,Math.max(cur.start+0.05,Number(cur.end)||cur.start+0.05)).toFixed(3));
            if(i+1<out.length){
                const nxt=out[i+1];
                const nxtStart=Math.max(0,Number(nxt.start)||0);
                if(cur.end>nxtStart){
                    const clampedEnd=Math.max(cur.start+0.05,Math.min(cur.end,nxtStart));
                    cur.end=Number(Math.min(limit,clampedEnd).toFixed(3));
                    if(cur.end>nxtStart){
                        nxt.start=cur.end;
                        nxt.end=Number(Math.min(limit,Math.max(nxt.start+0.05,Number(nxt.end)||nxt.start+0.05)).toFixed(3));
                    }
                }else if(nxtStart-cur.end>0&&nxtStart-cur.end<=gapMax){
                    cur.end=Number(Math.min(limit,nxtStart).toFixed(3));
                }
            }
            if(Array.isArray(cur.words)){
                for(const w of cur.words){
                    w.start=Number(Math.max(cur.start,Math.min(cur.end,Number(w.start)||cur.start)).toFixed(3));
                    w.end=Number(Math.max(w.start,Math.min(cur.end,Number(w.end)||w.start)).toFixed(3));
                }
            }
        }
        return out;
    }
    /* Embedded copy of static/anim_constants.json (fallback if the fetch fails); the export reads the same file. */
    const ANIM_DEFAULTS={
        fade:{duration:0.18},
        pop:{duration:0.16,from_scale:0.85},
        zoom_in:{duration:0.2,from_scale:0.7},
        bounce:{duration:0.28,from_scale:0.65,peak_scale:1.12,peak_at:0.6},
        blur_in:{duration:0.22,max_blur:0.012},
        slide_up:{duration:0.18,offset:0.035},
        typewriter:{char_duration:0.045,min_duration:0.4,word_reveal:0.85,min_word:0.08},
        word_pop:{scale:1.15},
        word_box:{pad_x:0.18,pad_y:0.08,radius:0.2},
        glow:{radius:0.0066},
        title:{fade_in:0.25,fade_out:0.35,y:0.28,scale:1.25,pad_x:0.45,pad_y:0.14,radius:0.28}
    };
    function mergeAnimConstants(loaded){
        const result=JSON.parse(JSON.stringify(ANIM_DEFAULTS));
        for(const [group,values] of Object.entries(result)){
            for(const key of Object.keys(values)){
                const value=Number(loaded?.[group]?.[key]);
                if(Number.isFinite(value)&&value>=0)values[key]=value;
            }
        }
        return result;
    }
    function entranceScale(anim,elapsed,constants=ANIM_DEFAULTS){
        const spec=constants[anim];
        const progress=Math.min(1,Math.max(0,elapsed)/spec.duration);
        if(spec.peak_scale!=null){
            const peakAt=spec.peak_at;
            if(progress<=peakAt)return spec.from_scale+(spec.peak_scale-spec.from_scale)*(progress/peakAt);
            return spec.peak_scale+(1-spec.peak_scale)*((progress-peakAt)/(1-peakAt));
        }
        return spec.from_scale+(1-spec.from_scale)*progress;
    }
    function computeLiveMusicState(vt, mp3Dur, cfg = {}, cues = []) {
        const mainVol = Math.max(0, Number(cfg.mainVol ?? 1) || 0);
        const musicVol = Math.max(0, Number(cfg.musicVol ?? 0.35) || 0);
        const start = Math.max(0, Number(cfg.start) || 0);
        const offset = Math.max(0, Number(cfg.offset) || 0);
        const maxDur = Math.max(0, Number(cfg.duration) || 0);
        const fadeIn = Math.max(0, Number(cfg.fadeIn) || 0);
        const fadeOut = Math.max(0, Number(cfg.fadeOut) || 0);
        const loop = Boolean(cfg.loop);
        const ducking = Boolean(cfg.ducking);
        const norm = Math.max(1, mainVol, musicVol);
        const videoVolume = Math.max(0, Math.min(1, mainVol / norm));
        const timeSec = Number(vt);
        const rel = timeSec - offset;
        if (!Number.isFinite(rel) || rel < 0 || (maxDur > 0 && rel > maxDur)) {
            return { active: false, targetTime: start, videoVolume, musicVolume: 0, ducked: false };
        }
        const durNum = Number(mp3Dur);
        const avail = (Number.isFinite(durNum) && durNum > start + 0.05) ? (durNum - start) : 0;
        if (!loop && avail > 0 && rel >= avail) {
            return { active: false, targetTime: durNum, videoVolume, musicVolume: 0, ducked: false };
        }
        const targetTime = start + (loop && avail > 0 ? (rel % avail) : rel);
        const playWin = maxDur > 0 ? (!loop && avail > 0 ? Math.min(maxDur, avail) : maxDur) : (!loop && avail > 0 ? avail : 0);
        let env = 1;
        if (fadeIn > 0 && rel < fadeIn) env *= Math.max(0, Math.min(1, rel / fadeIn));
        if (fadeOut > 0 && playWin > 0 && (playWin - rel) < fadeOut) env *= Math.max(0, Math.min(1, (playWin - rel) / fadeOut));
        const ducked = ducking && Array.isArray(cues) && cues.some((c) => timeSec >= Number(c.start) - 0.08 && timeSec <= Number(c.end) + 0.12);
        if (ducked) env *= 0.35;
        const musicVolume = Math.max(0, Math.min(1, (musicVol * env) / norm));
        return { active: true, targetTime, videoVolume, musicVolume, ducked };
    }
    return {validate, visualizerBars, detectBeats, splitSequence, splitCaption, mergeCaptions,
        chunkCues, transformCuesText, closeGapsAndFixOverlaps, computeLiveMusicState,
        normalizeWs, sameWords, sourceHash, setCueTranslation, translationState, ANIM_DEFAULTS, mergeAnimConstants, entranceScale};
})();
if(typeof module!=="undefined" && module.exports) module.exports=CaptionTiming;
/* Local caption editor. All imported text is rendered through textContent. */
(() => {
    'use strict';
    if(typeof document==='undefined')return;
    const $ = id => document.getElementById(id), video = $('video');
    const token = document.querySelector('meta[name="media-token"]').content;
    const copy = value => JSON.parse(JSON.stringify(value));
    /** The chosen font, then the fonts the exported video falls back to for Greek and Korean. */
    const fontStack=font=>`"${font}",${font==='Impact'?'"Black Han Sans",':''}Roboto,"Noto Sans KR",sans-serif`;
    const styleKeys = ['romanize','layout_enabled','line_spacing','letter_spacing','box_width','horizontal','alignment','box_padding','box_radius','track_mode','translation_language','translation_size','translation_color','translation_gap','hide_duplicate_translation','font','size','color','highlight','outline','outline_color','shadow','shadow_color','position','background','background_color','background_opacity','karaoke','cumulative','word_pop','word_box','animation','glow','visualizer','visualizer_style','visualizer_position','visualizer_height','visualizer_sensitivity','visualizer_color','video_filter','vignette','film_grain','sharpen','chromatic','noise_cancel','voice_isolation','audio_effect'];
    const styleChecks = ['layout_enabled','hide_duplicate_translation','romanize','background','karaoke','cumulative','word_pop','word_box','visualizer','vignette','noise_cancel','voice_isolation'];
    const styleNumbers = ['line_spacing','letter_spacing','box_width','horizontal','box_padding','box_radius','translation_size','translation_gap','size','outline','shadow','position','background_opacity','glow','visualizer_height','visualizer_sensitivity','film_grain','sharpen','chromatic'];
    const cssVideoFilters = {
        none:'',
        beauty:'blur(0.8px) contrast(1.08) brightness(1.05) saturate(1.15)',
        vhs:'contrast(1.16) saturate(1.12) drop-shadow(2px 0 0 rgba(255,0,80,0.5)) drop-shadow(-2px 0 0 rgba(0,242,234,0.5))',
        teal_orange:'contrast(1.2) saturate(1.25) hue-rotate(-12deg) sepia(0.15)',
        vaporwave:'contrast(1.25) saturate(1.65) hue-rotate(320deg)',
        bling:'contrast(1.25) brightness(1.08) saturate(1.35) drop-shadow(0 0 4px rgba(255,255,255,0.7))',
        fisheye:'contrast(1.05)',
        noir:'contrast(1.4) saturate(0.5) brightness(0.96)',
        bw:'grayscale(1)',
        sepia:'sepia(1)',
        vintage:'sepia(0.45) contrast(1.1) brightness(0.95)',
        cyberpunk:'contrast(1.25) saturate(1.6) hue-rotate(-12deg)',
        warm:'sepia(0.22) saturate(1.2) brightness(1.03)',
        cool:'saturate(1.1) contrast(1.08) hue-rotate(12deg)',
        dramatic:'contrast(1.35) brightness(0.96) saturate(0.85)',
        dreamy:'blur(1.2px) brightness(1.06) contrast(0.95) saturate(1.2)'
    };
    let ANIM = CaptionTiming.mergeAnimConstants(CaptionTiming.ANIM_DEFAULTS);
    if(typeof fetch==='function'){
        fetch('/static/anim_constants.json').then(r=>r.ok?r.json():null)
            .then(data=>{if(data&&typeof data==='object'&&data.fade){ANIM=CaptionTiming.mergeAnimConstants(data);}})
            .catch(()=>{});
    }
    let project = null, selected = -1, history = [], future = [], dirty = false;
    let compFilledSource = null;
    let saveTimer, pollTimer, saving = null, generation = 0, busy = false, dragging = false, pendingPreview = false, pendingExport = false;
    const clockNow = () => (typeof performance !== 'undefined' && performance.now ? performance.now() : Date.now());
    let animPreviewStart = 0, animPreviewType = null;
    function triggerAnimationPreview(type) {
        animPreviewType = type || (project?.style?.animation) || 'none';
        animPreviewStart = clockNow();
        drawCaption();
    }
    const say = (text, error = false) => {
        if(text==='Ready') text='';
        $('status').textContent = text; $('status').classList.toggle('error', error);
        document.querySelectorAll('dialog[open] .dialogStatus').forEach(node=>{node.textContent=error?text:'';});
    };
    /** Append a [Set up AI] action to the status line for a missing local model (never auto-downloads). */
    function offerSetup(hint) {
        if (!hint || typeof window.openAISetup !== 'function') return;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'status-setup';
        button.textContent = 'Set it up';
        button.onclick = () => window.openAISetup(hint);
        $('status').append(' ', button);
    }
    const media = name => `/api/captions/${project.id}/media/${encodeURIComponent(name)}`;
    const draftKey = kind => `creator-${kind}-${project.id}`;
    function readDraft(kind) {try{return JSON.parse(localStorage.getItem(draftKey(kind)));}catch{return null;}}
    function storeDraft(kind, value) {try{if(value===null)localStorage.removeItem(draftKey(kind));else localStorage.setItem(draftKey(kind),JSON.stringify(value));}catch{}}
    const snapshot = () => copy({cues:project.cues, style:project.style, timing:project.timing, translation_settings:project.translation_settings||{}});
    const current = () => project?.cues[selected];
    const fmt = t => `${Math.floor(t/60)}:${(t%60).toFixed(2).padStart(5,'0')}`;
    async function api(url, method = 'GET', body) {
        const options = {method, headers:{'X-Media-Token':token}};
        if (body instanceof FormData) options.body = body;
        else if (body !== undefined) { options.headers['Content-Type']='application/json'; options.body=JSON.stringify(body); }
        const response = await fetch(url, options);
        const data = await response.json().catch(() => ({error:'The app could not complete this request. Restart it if the connection was lost.'}));
        if (!response.ok) throw Object.assign(new Error(data.error || 'Request failed'), {status: response.status, setupHint: data.setup_hint});
        return data;
    }
    const act = fn => async event => { try { await fn(event); } catch (e) { say(e.message, true); offerSetup(e.setupHint); } };
    function checkpoint() { history.push(snapshot()); if (history.length>80) history.shift(); future=[]; }
    function changed(redraw = true) {
        for(const cue of project.cues){if(!cue.id)cue.id='cue_'+Date.now().toString(36)+'_'+Math.random().toString(36).slice(2);}

        if (redraw) {
            const cue=current();project.cues.sort((a,b)=>a.start-b.start);selected=project.cues.indexOf(cue);
        }
        dirty=true; generation++;storeDraft('captions',{revision:project.revision,data:snapshot()}); $('saveStatus').textContent='Saving…';
        clearTimeout(saveTimer); saveTimer=setTimeout(() => save().catch(e=>say(e.message,true)),900);
        if (redraw) { drawTimeline(); drawList(); fillSelection(); }
        drawCaption();drawKaraokeSummary();
    }
    function edit(fn, redraw = true) {
        if (!project || busy) return;
        checkpoint(); fn(); changed(redraw);
    }
    function timingEdit(fn) {
        if(!project||busy)return;
        const before=snapshot(), index=selected;
        try {
            fn();CaptionTiming.validate(project.cues,project.duration);
        } catch(e) {
            Object.assign(project,before);selected=index;
            fillSelection();say(e.message,true);return;
        }
        history.push(before);if(history.length>80)history.shift();future=[];changed();
    }
    async function save() {
        clearTimeout(saveTimer);
        if (saving) { await saving; return save(); }
        if (!project || !dirty || busy) return;
        const pid=project.id, version=generation, payload={...snapshot(),revision:project.revision};
        $('saveStatus').textContent='Saving…';
        saving=api(`/api/captions/${pid}`,'PUT',payload).then(data=>{
            project.revision=data.revision;
            if(version===generation) { dirty=false;storeDraft('captions',null); $('saveStatus').textContent='Saved'; }
        }).catch(e=>{ $('saveStatus').textContent='Not saved'; throw e; }).finally(()=>{saving=null;});
        await saving;
        if(dirty) return save();
    }
    function setBusy(value) {
        busy=value;
        document.body?.classList.toggle('is-busy',Boolean(value));
        document.body?.classList.toggle('no-project',!project);
        for(const node of document.querySelectorAll('.style input,.style select,.style button,[data-line-tools] input,[data-line-tools] textarea,[data-line-tools] button,.toolbar button,.toolbar input,#translateBar button,#translateBar select,[data-track],[data-shape-pill],#transcribe,#export,#renderCheck,#srt,#translationSrt,#bilingualSrt,#styledAss,#save,#paste,#subtitleFile,#reload,#undo,#redo,#add,#splitHere,#deleteHere')) node.disabled=value || !project;
        for(const node of document.querySelectorAll('#sequenceList input,#sequenceList select,#sequenceList button'))node.disabled=value||!project;
        for(const id of ['videoFile','projects','openLibrary','newSong','applyComposition','resetCompositionDraft']) $(id).disabled=value;
        for(const id of ['restoreComposition','duplicateProject','recoverEdits']) $(id).disabled=value||!project;
    }
    async function listProjects() {
        const items=await api('/api/captions');
        $('projects').replaceChildren(new Option('Saved projects…',''),...items.map(p=>new Option(p.name,p.id)));
        if(project) $('projects').value=project.id;
        drawRecentProjects(items);
        return items;
    }
    /** Start screen card with a still frame from the video. */
    function videoCard(name,detail,src,open) {
        const card=document.createElement('button');card.type='button';card.className='card';
        const frame=document.createElement('video');frame.muted=true;frame.preload='metadata';frame.src=src+'#t=1';frame.tabIndex=-1;
        const title=document.createElement('strong');title.textContent=name;title.title=name;
        const info=document.createElement('small');info.textContent=detail;
        card.append(frame,title,info);card.onclick=act(open);
        return card;
    }
    function drawRecentProjects(items) {
        $('recentSection').hidden=!items.length;
        $('recentProjects').replaceChildren(...items.slice(0,12).map(p=>videoCard(p.name.replace(/\.[a-z0-9]+$/i,''),
            p.lines?`${p.lines} caption${p.lines===1?'':'s'}`:'No captions yet',`/api/captions/${p.id}/media/preview.mp4`,()=>load(p.id))));
    }
    async function showStart() {
        await save();video.pause();
        document.body.classList.add('no-project');
        await listProjects();
    }
    async function load(pid) {
        await save(); video.pause(); clearTimeout(pollTimer);
        clearTimeout(uploadDraftTimer);
        await saveUploadDraft();
        const nextProject=await api(`/api/captions/${pid}`);
        clearUploadInputs();
        project=nextProject; selected=project.cues.length?0:-1;
        history=[];future=[];dirty=false;generation=0;
        if(project.width) mountVideo();
        fitZoom();switchDock('style');$('getCaptions').hidden=project.cues.length>0;
        const ts=project.translation_settings||{};
        $('translationNotes').value=ts.notes||'';$('translationGlossary').value=ts.glossary||'';
        restoringUploads=true;
        try {refresh(); await restoreUploadDraft();} finally {restoringUploads=false;}
        await finishCompositionSubmission();
        await listProjects();
        if(project.state==='busy') poll();
        else if(project.translation_proposal) await applyTranslations();
    }
    function mountVideo() {
        const url=media(project.preview||'preview.mp4');
        if(video.getAttribute('src')!==url) video.src=url;
        $('empty').hidden=true; $('empty').style.display='none';
        fitVideo();
    }
    function fitVideo() {
        const stage = $('stage');
        if (!stage) return;
        const parent = stage.parentElement;
        const availW = Math.max(160, (parent?.clientWidth || window.innerWidth || 1200) - 24);
        const availH = Math.max(160, (parent?.clientHeight || 600) - 24);
        const ratio = (project && project.width && project.height) ? (project.width / project.height) : (16 / 9);

        let h, w;
        if (availW / availH > ratio) {
            h = Math.round(availH);
            w = Math.round(h * ratio);
        } else {
            w = Math.round(availW);
            h = Math.round(w / ratio);
        }

        stage.style.height = h + 'px';
        stage.style.width = w + 'px';
        drawCaption();
    }
    function refresh() {
        setBusy(project?.state==='busy');
        if(!project) return;
        const translationSettings=project.translation_settings||{};
        $('translationNotes').value=translationSettings.notes||'';
        $('translationGlossary').value=translationSettings.glossary||'';
        const translationModel=translationSettings.model==='qwen3-4b-local'?'qwen3-4b':(translationSettings.model||'');
        if(translationModel&&!Array.from($('translationModel').options).some(o=>o.value===translationModel)) {
            $('translationModel').add(new Option(translationModel,translationModel));
        }
        $('translationModel').value=translationModel;
        for(const key of styleKeys) {
            if(key==='font' && project.style.font) {
                if(!Array.from($('font').options).some(o=>o.value===project.style.font)) {
                    $('font').add(new Option(project.style.font, project.style.font));
                }
            }
            if(styleChecks.includes(key)) $(key).checked=!!project.style[key]; else if(project.style[key]!==undefined) $(key).value=project.style[key];
        }
        $('saveStatus').textContent=dirty?'Saving…':'Saved';
        $('timingNote').textContent=({
            manual:'',
            estimated:'Evenly spaced estimates — adjust timing while listening. These lyrics have not been aligned to the audio.',
            automatic:'Automatic transcription — review words and timing, especially for songs.',
            aligned:'Lyrics matched to audio — review timing, especially sustained notes and repeated choruses. Every word remains editable.',
            imported:'Imported timings — review synchronization with this video.',
            edited:'Review timing while listening. Word timings are editable below.'
        })[project.timing] || 'Review timing while listening.';
        say(project.status,project.state==='error');
        if(project.state==='error')offerSetup(project.setup_hint);
        drawTimeline();drawList();fillSelection();drawDownloads();drawCaption();drawKaraokeSummary();drawComposition();
        document.body?.classList.toggle('has-lines',project.cues.length>0);
        $('reviewLyrics').hidden=!project.lyric_proposal;
        $('lyricsOffer').hidden=project.timing!=='automatic'||!project.cues.length;
    }
    function poll() {
        clearTimeout(pollTimer);
        pollTimer=setTimeout(async()=>{
            try {
                project=await api(`/api/captions/${project.id}`);
                if(project.state==='busy') {say(project.status);poll();return;}
                await finishCompositionSubmission();
                if(project.width) mountVideo();
                selected=project.cues.length?Math.max(0,Math.min(selected,project.cues.length-1)):-1; refresh();
                if(pendingPreview && project.last_render && project.last_render.startsWith('check_') && project.state==='ready') {
                    $('renderVideo').src=media(project.last_render); $('renderDialog').showModal();
                }
                if(pendingExport && project.state==='ready') {
                    say('Your video is ready.');
                    $('exportedLink').href=media(project.last_render||project.exports.at(-1))+'?download=1';
                    // A finished export is already in the Exports folder, so offer the folder instead of a second copy.
                    const saved=Boolean(project.last_export_path);
                    $('openExported').hidden=!saved;$('exportedLink').hidden=saved;
                    $('exportDoneText').textContent=saved?'Your video is ready, in Exports > Captions Studio':'Your video is ready';
                    $('exportDone').hidden=false;$('exportDialog').showModal();
                }
                pendingPreview=pendingExport=false;
                if(project.state==='ready' && project.lyric_proposal) showLyricReview();
                if(project.state==='ready' && project.translation_proposal) await applyTranslations();
                if(project.cues.length) $('getCaptions').hidden=true;
                await listProjects();
            } catch(e) {say(e.message,true);setBusy(false);}
        },1000);
    }
    function hexToRgba(hex, opacity = 100) {
        const clean = String(hex || '#0a0c14').replace('#', '');
        const full = clean.length === 3 ? clean.replace(/(.)/g, '$1$1') : clean;
        const r = parseInt(full.slice(0, 2), 16) || 0;
        const g = parseInt(full.slice(2, 4), 16) || 0;
        const b = parseInt(full.slice(4, 6), 16) || 0;
        const a = Math.max(0, Math.min(1, Number(opacity ?? 100) / 100));
        return `rgba(${r},${g},${b},${a.toFixed(2)})`;
    }
    function contrastHex(hex) {
        const clean = String(hex || '#ffdc55').replace('#', '');
        if (clean.length < 6) return '#090a0f';
        const r = parseInt(clean.slice(0, 2), 16) || 0;
        const g = parseInt(clean.slice(2, 4), 16) || 0;
        const b = parseInt(clean.slice(4, 6), 16) || 0;
        return (0.299 * r + 0.587 * g + 0.114 * b) > 150 ? '#090a0f' : '#ffffff';
    }
    function composeTextShadow(s, h) {
        const parts = [];
        const sh = h * Number(s.shadow || 0) / 360;
        if (sh > 0) parts.push(`${(sh * 0.8).toFixed(1)}px ${(sh * 1.1).toFixed(1)}px ${(sh * 0.9).toFixed(1)}px ${hexToRgba(s.shadow_color || '#000000', 82)}`);
        const glowPx = h * ANIM.glow.radius * Number(s.glow || 0);
        if (glowPx > 0) parts.push(`0 0 ${glowPx.toFixed(1)}px ${s.highlight}`);
        return parts.length ? parts.join(', ') : 'none';
    }
    function rangeBadgeText(id, val) {
        const n = Number(val);
        if (!Number.isFinite(n)) return String(val ?? '');
        if (['size', 'position', 'horizontal', 'box_width', 'background_opacity', 'visualizer_height', 'sticker_scale', 'sticker_opacity'].includes(id)) return `${Math.round(n)}%`;
        if (id === 'line_spacing') return `${n.toFixed(2).replace(/0$/, '')}x`;
        if (id === 'glow' || id === 'visualizer_sensitivity') return n.toFixed(1);
        return String(Math.round(n * 10) / 10);
    }
    function drawVisualizer() {
        const vcanvas=$('stageVisualizer');
        if(!project || !vcanvas) return;
        const s=project.style||{};
        const showVis=!!s.visualizer;
        vcanvas.hidden=!showVis;
        if(!showVis) return;
        const w=Math.max(1,$('stage').clientWidth||600), h=Math.max(1,$('stage').clientHeight||380);
        vcanvas.width=w; vcanvas.height=h;
        const vctx=vcanvas.getContext('2d');
        vctx.fillStyle=s.visualizer_color||'#bba6ff';
        vctx.globalAlpha=0.85;
        const rects=CaptionTiming.visualizerBars(project.peaks,project.duration,video.currentTime,w,h,s);
        rects.forEach(([x1,y1,x2,y2])=>vctx.fillRect(x1,y1,Math.max(1,x2-x1),Math.max(1,y2-y1)));
    }
    let sharedLayoutKey='',sharedLayoutRows=null,sharedLayoutPending='';
    function drawSharedLayout(box,cue,s,h){
        const key=JSON.stringify([project.id,cue,s,project.width,project.height]);
        if(key!==sharedLayoutKey){
            if(sharedLayoutPending!==key){
                sharedLayoutPending=key;
                api(`/api/captions/${project.id}/layout`,'POST',{cue,style:s,editor_preview:true}).then(data=>{
                    if(sharedLayoutPending===key){sharedLayoutKey=key;sharedLayoutRows=data.rows;drawCaption();}
                }).catch(e=>{if(sharedLayoutPending===key){sharedLayoutKey=key;sharedLayoutRows=[];say(e.message,true);}});
            }
            return;
        }
        box.replaceChildren();Object.assign(box.style,{left:'0',width:'100%',top:'0',height:'100%',transform:'none',opacity:'1',filter:'none'});
        function appendFontRuns(node,text,offset,runs){
            if(!runs){node.textContent=text;return;}
            let cursor=0;
            for(const run of runs){
                const from=Math.max(offset,cursor),to=Math.min(offset+text.length,cursor+run.text.length);
                if(to>from){const span=document.createElement('span');span.style.fontFamily=JSON.stringify(run.font);span.textContent=text.slice(from-offset,to-offset);node.append(span);}
                cursor+=run.text.length;
            }
        }
        for(const row of sharedLayoutRows||[]){
            const line=document.createElement('div');const xShift=row.alignment==='left'?'0':row.alignment==='right'?'-100%':'-50%';
            const rowPadding=s.background?h*(s.box_padding||0)/100:0;
            const originX=row.alignment==='left'?`${rowPadding}px`:row.alignment==='right'?`calc(100% - ${rowPadding}px)`:'50%';
            Object.assign(line.style,{position:'absolute',left:(row.x/project.width*100)+'%',top:(row.y/project.height*100)+'%',
                transformOrigin:`${originX} calc(100% - ${rowPadding}px)`,
                boxSizing:'content-box',width:s.background?h*row.width/project.height+'px':'max-content',
                transform:`translate(${xShift},-100%)`,fontFamily:fontStack(s.font),fontSize:h*row.size/100+'px',whiteSpace:'pre',lineHeight:'1',marginLeft:s.background?(row.alignment==='left'?-1:row.alignment==='right'?1:0)*h*(s.box_padding||0)/100+'px':'0',marginTop:s.background?h*(s.box_padding||0)/100+'px':'0',
                letterSpacing:h*(row.letter_spacing??s.letter_spacing??0)/100+'px',color:row.color,textAlign:row.alignment,
                webkitTextStroke:`${2*h*(s.outline??2)/360}px ${s.outline_color||'#000000'}`,textShadow:composeTextShadow(s,h),
                background:s.background?hexToRgba(s.background_color||'#0a0c14',s.background_opacity??78):'transparent',padding:s.background?h*(s.box_padding||0)/100+'px':'0',borderRadius:h*(s.box_radius||0)/100+'px'});
            if(row.pending){
                // Editor-only: unapproved translations stay visible but dimmed; exports omit them.
                line.classList.add?.('pendingTranslation');
                Object.assign(line.style,{opacity:'.45',fontStyle:'italic',outline:'1px dashed rgba(255,214,10,.75)',outlineOffset:'3px'});
                line.title='Needs review: not included in exports until you Keep it.';
            }
            const elapsed=video.currentTime-cue.start,remaining=cue.end-video.currentTime;
            const anim=s.animation==='pop_in'?'pop':s.animation, tw=ANIM.typewriter;
            if(row.track!=='translation'&&anim==='fade')line.style.opacity=String(Math.max(0,Math.min(1,elapsed/ANIM.fade.duration,remaining/ANIM.fade.duration)));
            if(row.track!=='translation'&&(anim==='pop'||anim==='zoom_in'||anim==='bounce')&&elapsed<ANIM[anim].duration)line.style.transform+=` scale(${CaptionTiming.entranceScale(anim,elapsed,ANIM)})`;
            if(row.track!=='translation'&&anim==='blur_in'&&elapsed<ANIM.blur_in.duration)line.style.filter=`blur(${(h*ANIM.blur_in.max_blur*(1-Math.max(0,elapsed)/ANIM.blur_in.duration)).toFixed(1)}px)`;
            if(row.track!=='translation'&&anim==='slide_up'&&elapsed<ANIM.slide_up.duration)line.style.marginTop=(rowPadding+h*ANIM.slide_up.offset*(1-Math.max(0,elapsed)/ANIM.slide_up.duration))+'px';
            if(row.track!=='translation' && row.words.length){
                let wordOffset=0;
                row.words.forEach((w,i)=>{if(anim==='typewriter'&&w.start>video.currentTime)return;if(i)line.append(' ');const word=document.createElement('span');word.textContent=w.text;
                    if(anim==='typewriter'&&video.currentTime<w.end){const chars=Array.from(w.text);word.textContent=chars.slice(0,Math.max(1,Math.ceil(chars.length*(video.currentTime-w.start)/(Math.max(tw.min_word,w.end-w.start)*tw.word_reveal)))).join('');}
                    const active=w.start<=video.currentTime&&video.currentTime<w.end;
                    if(active&&s.word_box){
                        const wb=ANIM.word_box;
                        Object.assign(word.style,{display:'inline-block',backgroundColor:s.highlight,color:contrastHex(s.highlight),
                            borderRadius:wb.radius+'em',padding:`${wb.pad_y}em ${wb.pad_x}em`,webkitTextStroke:'0px transparent',textShadow:'none'});
                    } else if(s.cumulative?video.currentTime>=w.start:s.karaoke&&active)word.style.color=s.highlight;
                    if(active&&s.word_pop)Object.assign(word.style,{display:'inline-block',transform:`scale(${ANIM.word_pop.scale})`});
                    const start=row.text.indexOf(w.text,wordOffset);wordOffset=start+w.text.length;
                    const visibleText=word.textContent;word.textContent='';appendFontRuns(word,visibleText,start,row.runs);
                    line.append(word);});
            }else {let text=row.text;if(row.track!=='translation'&&anim==='typewriter'){const chars=Array.from(row.text),d=Math.min(cue.end-cue.start,Math.max(tw.min_duration,chars.length*tw.char_duration));text=chars.slice(0,Math.max(1,Math.ceil(chars.length*elapsed/d))).join('');}appendFontRuns(line,text,0,row.runs);}
            box.append(line);
        }
    }
    function drawCaption() {
        const box=$('caption');box.replaceChildren();
        if(!project) return;
        drawVisualizer();
        let cue=project.cues.find(c=>c.start<=video.currentTime && c.end>video.currentTime);
        const s={...project.style,...(cue?.style_override||{})}, h=$('stage').clientHeight||380;
        const baked=project.composition||{};
        const fxAlreadyBaked = baked.fx_baked !== false && (baked.video_filter !== undefined || baked.vignette !== undefined);
        const activeFilter = (!fxAlreadyBaked || (s.video_filter||'none')!==(baked.video_filter||'none')) ? (s.video_filter||'none') : 'none';
        const rgbShift = (!fxAlreadyBaked ? (s.chromatic > 0) : ((s.chromatic||0)!==(baked.chromatic||0) && s.chromatic>0)) ? ` drop-shadow(-${Math.max(1,Math.round(s.chromatic/2))}px 0 0 rgba(255,0,80,.55)) drop-shadow(${Math.max(1,Math.round(s.chromatic/2))}px 0 0 rgba(0,220,255,.55))` : '';
        video.style.filter = ((cssVideoFilters[activeFilter]||'')+rgbShift).trim();
        video.style.borderRadius = activeFilter === 'fisheye' ? '28px' : '';
        video.style.transform = activeFilter === 'fisheye' ? 'scale(1.05)' : '';
        const vig=$('stageVignette');
        if(vig) vig.hidden = !(s.vignette || activeFilter==='vintage' || activeFilter==='dramatic');
        const compSet=project.studio?.settings||project.composition||{};
        const showTitle=Boolean(compSet.title_text && compSet.title_duration>0 && video.currentTime>=0 && video.currentTime<=compSet.title_duration);
        drawTitleCard(compSet,showTitle,s,h);
        const st=$('stageSticker');
        if(st) {
            // Use live form values so placement/face-snap changes show before Apply; fall back to saved settings.
            const stk={...compSet, ...liveStickerSettings()};
            const stickerAsset=project.studio?.assets?.sticker;
            const hasStk=(stickerAsset || selectedEmoji) && (Number(stk.sticker_duration)>0) && project.composition?.sticker_baked===false;
            const stkStart=Number(stk.sticker_start)||0;
            const stkDur=Number(stk.sticker_duration)||0;
            const inRange=hasStk && video.currentTime>=stkStart && video.currentTime<=(stkStart+stkDur);
            if(inRange) {
                st.hidden=false;
                const scalePct=Number(stk.sticker_scale)||25;
                const posX=stk.sticker_x!==undefined?Number(stk.sticker_x):85;
                const posY=stk.sticker_y!==undefined?Number(stk.sticker_y):15;
                const rawOp=stk.sticker_opacity!==undefined?Number(stk.sticker_opacity):1;
                const op=rawOp>1?rawOp/100:rawOp;
                // Same geometry as export: centre at x%/y%, width = video width × scale%, kept inside the frame.
                const stageW=$('stage').clientWidth||1, stageH=$('stage').clientHeight||1;
                const boxW=stageW*scalePct/100;
                const boxH=st.offsetHeight||boxW;
                st.style.width=boxW+'px';
                st.style.left=Math.max(0,Math.min(stageW-boxW,stageW*posX/100-boxW/2))+'px';
                st.style.top=Math.max(0,Math.min(stageH-boxH,stageH*posY/100-boxH/2))+'px';
                st.style.opacity=String(op);
                let stTransform='none';
                const elapsed=video.currentTime-stkStart;
                const remain=(stkStart+stkDur)-video.currentTime;
                if(stk.sticker_anim==='pop' && elapsed<0.22) {
                    stTransform=`scale(${(0.5+0.5*(elapsed/0.22)).toFixed(2)})`;
                } else if(stk.sticker_anim==='fade') {
                    const fade=Math.min(stk.sticker_duration/2,Number(stk.sticker_fade)||0);
                    if(fade>0)st.style.opacity=String(Math.max(0,Math.min(op, op*elapsed/fade, op*remain/fade)));
                } else if(stk.sticker_anim==='slide' && elapsed<0.22) {
                    stTransform=`translateY(${-stageH*0.04*(1-elapsed/0.22)}px)`;
                }
                st.style.transform=stTransform;
                if(selectedEmoji) {
                    const key='emoji:'+selectedEmoji;
                    if(st.dataset.src!==key) {
                        st.dataset.src=key;
                        st.replaceChildren();
                        const span=document.createElement('span');
                        span.textContent=selectedEmoji;
                        span.style.cssText='line-height:1;display:block;text-align:center;filter:drop-shadow(0 4px 12px rgba(0,0,0,0.6));';
                        st.append(span);
                    }
                    st.firstChild.style.fontSize=(boxW*0.86)+'px';
                } else if(stickerAsset) {
                    const src=media(stickerAsset.file);
                    if(st.dataset.src!==src) {
                        st.dataset.src=src;
                        st.innerHTML=`<img src="${src}" style="width:100%;height:auto;display:block;filter:drop-shadow(0 4px 12px rgba(0,0,0,0.6));" alt="sticker">`;
                    }
                }
            } else {
                st.hidden=true;
            }
        }

        const now = clockNow();
        let previewElapsed = animPreviewStart > 0 ? (now - animPreviewStart) / 1000 : null;
        let isPreviewing = previewElapsed !== null && previewElapsed < 1.35;
        if (!video.paused && isPreviewing) {
            animPreviewStart = 0;
            animPreviewType = null;
            isPreviewing = false;
            previewElapsed = null;
        } else if (!isPreviewing && animPreviewStart > 0) {
            animPreviewStart = 0;
            animPreviewType = null;
        }

        const activeAnim = isPreviewing ? (animPreviewType || s.animation || 'none') : (s.animation || 'none');

        if (isPreviewing && !cue) {
            cue = current() || project.cues[0] || {
                text: 'Preview Lyrics Animation',
                start: 0,
                end: 2.5,
                words: [
                    { start: 0.0, end: 0.6, text: 'Preview' },
                    { start: 0.6, end: 1.4, text: 'Lyrics' },
                    { start: 1.4, end: 2.3, text: 'Animation' }
                ]
            };
        }

        // Same constants and curves as the ASS export (static/anim_constants.json).
        let animTransform='translateY(-100%)', animOpacity='1', animFilter='none';
        const shownAnim=activeAnim==='pop_in'?'pop':activeAnim;
        if(cue && shownAnim && shownAnim!=='none') {
            const animElapsed = isPreviewing ? previewElapsed : Math.max(0, video.currentTime - cue.start);
            const animRemain = isPreviewing ? Math.max(0, 1.35 - previewElapsed) : Math.max(0, cue.end - video.currentTime);
            if(shownAnim==='fade') {
                animOpacity=String(Math.max(0,Math.min(1, animElapsed/ANIM.fade.duration, animRemain/ANIM.fade.duration)));
            } else if((shownAnim==='pop'||shownAnim==='zoom_in'||shownAnim==='bounce') && animElapsed < ANIM[shownAnim].duration) {
                animTransform=`translateY(-100%) scale(${CaptionTiming.entranceScale(shownAnim,animElapsed,ANIM).toFixed(3)})`;
            } else if(shownAnim==='blur_in' && animElapsed < ANIM.blur_in.duration) {
                const blurPx=h*ANIM.blur_in.max_blur*(1-animElapsed/ANIM.blur_in.duration);
                animFilter=`blur(${blurPx.toFixed(1)}px)`;
            } else if(shownAnim==='slide_up' && animElapsed < ANIM.slide_up.duration) {
                const dy=h*ANIM.slide_up.offset*(1-animElapsed/ANIM.slide_up.duration);
                animTransform=`translateY(calc(-100% + ${dy.toFixed(1)}px))`;
            }
        }
        Object.assign(box.style,{fontFamily:fontStack(s.font),fontSize:h*s.size/100+'px',color:s.color,
            top:s.position+'%',webkitTextStroke:`${2*h*s.outline/360}px ${s.outline_color||'#000000'}`,
            transform:animTransform,opacity:animOpacity,filter:animFilter,textShadow:composeTextShadow(s,h)});
        if(isPreviewing && cue) {
            $('playingCaption').textContent = `Previewing animation: ${activeAnim} · ${cue.text}`;
        } else {
            $('playingCaption').textContent=cue ? 'Playing: '+cue.text+((s.karaoke||s.cumulative||s.word_pop||s.word_box)&&!cue.words?.length?'':'') : (showTitle ? 'Title card: '+compSet.title_text : '');
        }
        if(!cue) return;
        const content=document.createElement('span');
        content.style.background=s.background?hexToRgba(s.background_color||'#0a0c14',s.background_opacity??78):'transparent';
        if(s.background) Object.assign(content.style,{padding:'.14em .45em',borderRadius:'.28em',boxDecorationBreak:'clone',webkitBoxDecorationBreak:'clone'});

        const isTypewriter = (activeAnim === 'typewriter');
        let effectiveTime = video.currentTime;
        if(isPreviewing && isTypewriter && cue) {
            const cueSpan = Math.max(0.5, (cue.end || 2.5) - (cue.start || 0));
            const frac = Math.min(1, Math.max(0, previewElapsed / 1.15));
            effectiveTime = (cue.start || 0) + frac * cueSpan;
        }

        if(cue.words?.length) {
            const separators = cue.text.match(/\s+/g) || [];
            let isTypingActive = false;

            cue.words.forEach((w,i)=>{
                if(isTypewriter && w.start > effectiveTime) {
                    return;
                }
                if(i > 0) {
                    const prevWord = cue.words[i - 1];
                    if(!isTypewriter || prevWord.start <= effectiveTime) {
                        content.append(separators[i - 1] || ' ');
                    }
                }
                const span=document.createElement('span');
                const isWordActive = w.start <= effectiveTime && effectiveTime < w.end;
                const isWordLit = s.cumulative ? (effectiveTime >= w.start) : (isWordActive && s.karaoke);

                let wordText = w.text;
                if(isTypewriter && isWordActive) {
                    isTypingActive = true;
                    const wElapsed = Math.max(0, effectiveTime - w.start);
                    const wDur = Math.max(ANIM.typewriter.min_word, w.end - w.start);
                    const charProgress = Math.min(1, Math.max(0, wElapsed / (wDur * ANIM.typewriter.word_reveal)));
                    const letters = Array.from(w.text);
                    const charsToShow = Math.max(1, Math.min(letters.length, Math.ceil(letters.length * charProgress)));
                    wordText = letters.slice(0, charsToShow).join('');
                }

                span.textContent=wordText;
                if(isWordActive && s.word_box) {
                    const wb=ANIM.word_box;
                    Object.assign(span.style,{display:'inline-block',backgroundColor:s.highlight,color:contrastHex(s.highlight),
                        borderRadius:wb.radius+'em',padding:`${wb.pad_y}em ${wb.pad_x}em`,webkitTextStroke:'0px transparent',textShadow:'none'});
                } else if(isWordLit) {
                    span.style.color=s.highlight;
                }
                if(isWordActive && s.word_pop) {
                    Object.assign(span.style,{display:'inline-block',transform:`scale(${ANIM.word_pop.scale})`});
                }
                content.append(span);
            });

            // The blinking cursor is an editor hint for the animation demo only; exports never draw it.
            if(isPreviewing && isTypewriter && (isTypingActive || (cue.words.length > 0 && effectiveTime < cue.words[0].start))) {
                const cursor = document.createElement('span');
                cursor.className = 'typewriterCursor';
                cursor.textContent = '▎';
                cursor.style.color = s.highlight || '#fff';
                content.append(cursor);
            }
        } else {
            let displayText = cue.text;
            let showCursor = false;
            if(isTypewriter) {
                let frac;
                if(isPreviewing) {
                    frac = Math.min(1, previewElapsed / 1.15);
                } else {
                    const elapsed = Math.max(0, video.currentTime - cue.start);
                    const typeDur = Math.min(cue.end - cue.start, Math.max(ANIM.typewriter.min_duration, (cue.text || '').length * ANIM.typewriter.char_duration));
                    frac = Math.min(1, elapsed / typeDur);
                }
                const visibleCount = Math.max(1, Math.min(cue.text.length, Math.ceil(frac * cue.text.length)));
                displayText = cue.text.slice(0, visibleCount);
                if(isPreviewing && visibleCount < cue.text.length) showCursor = true;
            }
            content.textContent = displayText;
            if(showCursor) {
                const cursor = document.createElement('span');
                cursor.className = 'typewriterCursor';
                cursor.textContent = '▎';
                cursor.style.color = s.highlight || '#fff';
                content.append(cursor);
            }
        }
        box.append(content);
        // Background plates and active-word boxes use the shared server layout so rounded boxes match the export.
        if(cue&&(cue.style_override||s.layout_enabled||s.romanize||s.background||s.word_box||s.track_mode&&s.track_mode!=='original'))drawSharedLayout(box,cue,s,h);
        else Object.assign(box.style,{left:'6%',width:'88%',height:'auto'});
    }
    function drawTitleCard(compSet,show,s,h) {
        let card=$('stageTitle');
        if(!card){
            if(!show||!$('stage')?.append)return;
            card=document.createElement('div');card.id='stageTitle';card.className='stageTitle';$('stage').append(card);
        }
        card.hidden=!show;
        if(!show)return;
        const spec=ANIM.title,t=video.currentTime,duration=Number(compSet.title_duration)||0;
        card.textContent=compSet.title_text;
        Object.assign(card.style,{position:'absolute',left:'50%',top:(spec.y*100)+'%',transform:'translate(-50%,-50%)',
            fontFamily:fontStack(s.font),fontSize:(h*s.size/100*spec.scale)+'px',color:s.color,
            padding:`${spec.pad_y}em ${spec.pad_x}em`,borderRadius:spec.radius+'em',background:'rgba(10,12,20,.78)',
            lineHeight:'1.2',whiteSpace:'nowrap',pointerEvents:'none',zIndex:'4',webkitTextStroke:`${2*h*s.outline/360}px black`,
            opacity:String(Math.max(0,Math.min(1,t/spec.fade_in,(duration-t)/spec.fade_out)))});
    }
    function drawTranslationReview(c) {
        const lang=project?.style?.translation_language||'en';
        const state=c?CaptionTiming.translationState(c,lang,project.style):{};
        const box=$('translationReviewBox');
        if(box){
            box.hidden=!state.pending;
            if(state.pending){
                $('translationReviewText').textContent=state.entry.status==='stale'
                    ?'The original line changed after this translation was written. It is hidden from exports until you keep or retranslate it.'
                    :(state.entry.note||'Suggested translation. It is hidden from exports until you keep it.');
            }
        }
        const note=$('duplicateNote');
        if(note){
            const duplicate=Boolean(c&&state.hasText&&state.entry.status==='approved'&&project.style.track_mode==='both'&&project.style.hide_duplicate_translation!==false
                &&CaptionTiming.sameWords(state.entry.text,c.text));
            note.hidden=!duplicate;
            if($('showDuplicateTranslation'))$('showDuplicateTranslation').checked=Boolean(c?.show_duplicate_translation);
        }
        drawVersion(c);
    }
    /* The other model's translation of a line, kept only until the page closes. */
    const versions=new Map();
    let versionLoading=null,secondModel=null,secondAsked='';
    /** Ask once per project whether a second model is installed. This loads no model. */
    async function findSecondModel() {
        const id=project.id;if(secondAsked===id)return;
        secondAsked=id;secondModel=null;
        const {model}=await api(`/api/captions/${id}/another-version`).catch(()=>({}));
        if(project?.id===id&&secondAsked===id){secondModel=model||null;drawVersion(current());}
    }
    const versionKey=(c,lang)=>JSON.stringify([c.id,lang,c.text]);
    function drawVersion(c) {
        const lang=project?.style?.translation_language||'en',state=c?CaptionTiming.translationState(c,lang,project.style):{};
        const offer=Boolean(secondModel&&state.hasText&&!state.duplicate),key=c&&versionKey(c,lang),found=offer&&versions.get(key);
        $('versionBox').hidden=!found;
        if(found){$('versionFrom').textContent=found.from;$('versionText').textContent=found.text;}
        $('anotherVersion').hidden=!offer||Boolean(found);
        $('anotherVersion').disabled=!c||busy||Boolean(versionLoading);
        $('anotherVersion').textContent=versionLoading&&versionLoading===key?'Loading the other model…':'Another version';
        if(state.hasText)findSecondModel();
    }
    /** Moving a focused field makes the browser fire its change event halfway through a redraw, so finish it first. */
    function finishTyping() {
        const field=document.activeElement;
        if(field&&$('selection').contains?.(field)) field.blur();
    }
    function select(index,seek=true) {
        if(index!==selected) finishTyping();
        if(activePane!=='style') switchDock('style');
        selected=index;
        drawList();fillSelection();drawTimeline();drawCaption();
        listRows.find(r=>r.index===selected)?.row.scrollIntoView?.({block:'nearest'});
        if(seek&&current()&&Number.isFinite(current().start)) video.currentTime=Math.max(0,Math.min(project.duration,current().start+.01));
    }
    /* The caption list is edited in place: the one editor node lives inside the selected row. Rows are reused so
       that a redraw never takes the cursor away from someone who is typing. */
    let listRows=[];
    function captionRow() {
        const row=document.createElement('div');row.className='cue';
        const time=document.createElement('button');time.type='button';time.className='cueTime';
        const body=document.createElement('div');body.className='cueBody';
        const text=document.createElement('p');text.className='cueText';
        const roman=document.createElement('p');roman.className='cueRoman';
        const trans=document.createElement('p');trans.className='cueTranslation';
        body.append(text,roman,trans);row.append(time,body);
        const parts={row,time,body,text,roman,trans,index:-1,key:''};
        const open=(field)=>{if(parts.index===selected&&row.className.includes('active')&&!field)return;select(parts.index);if(field)focusEnd(field);};
        time.onclick=()=>select(parts.index);
        text.onclick=()=>open('text');
        roman.onclick=()=>open('romanText');
        trans.onclick=()=>open('sideTranslationText');
        return parts;
    }
    function focusEnd(id) {
        const field=$(id);field?.focus?.();
        if(field?.setSelectionRange) field.setSelectionRange(field.value.length,field.value.length);
    }
    function growEditor() {
        for(const id of ['text','romanText','sideTranslationText']) {
            const field=$(id);if(!field?.style||!field.scrollHeight) continue;
            field.style.height='auto';field.style.height=field.scrollHeight+'px';
        }
    }
    const shortTime=t=>`${Math.floor(t/60)}:${String(Math.floor(t%60)).padStart(2,'0')}`;
    let translationSetup=null, translationModelsLoaded=false, translationModelsPending=null;
    const languageName=code=>[...($('translation_language').options||[])].find(o=>o.value===code)?.textContent||code;
    /* Romanized lines come from the server's rules, so the list, the preview and the video always agree. */
    const romanLines=new Map();
    const ROMAN_SCRIPT=/[\u3131-\u3163\uac00-\ud7a3\u0370-\u03ff\u1f00-\u1fff]/;
    let romanLoading=false;
    async function loadRomanLines() {
        const lines=[...new Set((project?.cues||[]).map(c=>c.text.trim()).filter(t=>ROMAN_SCRIPT.test(t)&&!romanLines.has(t)))];
        if(romanLoading||!lines.length)return;
        romanLoading=true;
        try {
            const data=await api('/api/captions/romanize','POST',{lines});
            lines.forEach((t,i)=>romanLines.set(t,data.lines[i]));
        } catch(e) {say(e.message,true);return;} finally {romanLoading=false;}
        drawList();drawRoman(current());
    }
    const romanLine=c=>c.romanized?.source===c.text.trim()&&c.romanized.text||romanLines.get(c.text.trim())||'';
    function drawRoman(c) {
        const shown=Boolean(c&&project.style.romanize&&ROMAN_SCRIPT.test(c.text));
        $('romanText').hidden=!shown;
        if(shown&&document.activeElement!==$('romanText'))$('romanText').value=romanLine(c);
        growEditor();
    }
    function drawList() {
        const list=$('cueList'),cues=project?.cues||[];
        const romanizable=cues.some(c=>ROMAN_SCRIPT.test(c.text)),romanOn=Boolean(romanizable&&project.style.romanize);
        $('romanizeRow').hidden=!romanizable;
        if(romanOn)loadRomanLines();
        const q=String($('cueSearch')?.value||'').trim().toLowerCase(),lang=project?.style?.translation_language||'en';
        const shown=cues.map((c,i)=>[c,i]).filter(([c,i])=>!q||i===selected||c.text.toLowerCase().includes(q)
            ||Object.values(c.translations||{}).some(tr=>String(tr?.text||'').toLowerCase().includes(q)));
        const before=listRows.length;
        while(listRows.length<shown.length) listRows.push(captionRow());
        listRows.length=shown.length;
        if(before!==shown.length||list.children.length!==shown.length) list.replaceChildren(...listRows.map(r=>r.row));
        const editor=$('selection');
        let editorPlaced=false;
        shown.forEach(([c,i],n)=>{
            const parts=listRows[n],active=i===selected,state=CaptionTiming.translationState(c,lang,project.style);
            parts.index=i;
            parts.row.className='cue'+(active?' active':'')+(state.pending?' pending':'')+(c.karaoke?.state==='review'?' unsure':'');
            parts.time.textContent=shortTime(c.start);
            parts.time.title=`${fmt(c.start)} to ${fmt(c.end)}`;
            parts.text.textContent=c.text;
            parts.roman.textContent=romanOn&&ROMAN_SCRIPT.test(c.text)?romanLine(c):'';parts.roman.hidden=!parts.roman.textContent;
            parts.trans.textContent=state.hiddenDuplicate?`Already in ${languageName(lang)}`:state.hasText?state.entry.text:'Add a translation';
            parts.trans.classList?.toggle('empty',!state.hasText||state.hiddenDuplicate);
            if(active){editorPlaced=true;if(editor.parentElement!==parts.body){finishTyping();parts.body.append(editor);}}
        });
        editor.hidden=!editorPlaced;
        $('cueCountBadge').textContent=q?`${shown.length} of ${cues.length}`:`${cues.length} line${cues.length===1?'':'s'}`;
        document.body?.classList.toggle('has-lines',cues.length>0);
        growEditor();
    }
    /** Mark the line being sung and keep it in view while the video plays. */
    let playingRow=null;
    function followPlayback() {
        const t=video.currentTime,index=project.cues.findIndex(c=>c.start<=t&&c.end>t);
        const parts=index<0?null:listRows.find(r=>r.index===index);
        if(parts?.row!==playingRow) {
            playingRow?.classList?.toggle('now',false);
            playingRow=parts?.row||null;
            playingRow?.classList?.toggle('now',true);
            if(!video.paused) playingRow?.scrollIntoView?.({block:'nearest'});
        }
        const scroll=$('timelineScroll'),width=$('timeline').clientWidth;
        if(!video.paused&&width>scroll.clientWidth+4) {
            const x=t/project.duration*width;
            if(x<scroll.scrollLeft||x>scroll.scrollLeft+scroll.clientWidth*.9) scroll.scrollLeft=x-scroll.clientWidth*.1;
        }
    }
    function syncRangeBadges() {
        for(const key of styleNumbers){
            const el=$(key), b=el?.nextElementSibling;
            if(b?.classList?.contains('rangeVal')) b.textContent=rangeBadgeText(key, el.value);
        }
    }
    function fillSelection() {
        const c=current();
        if(project){
            const effective={...project.style,...($('styleScope').value==='selected'?c?.style_override||{}:{})};
            for(const key of styleKeys){
                if(styleChecks.includes(key))$(key).checked=!!effective[key];
                else if(effective[key]!==undefined)$(key).value=effective[key];
            }
            syncRangeBadges();
        }
        const tr=c?.translations?.[project?.style.translation_language||'en'];
        $('sideTranslationText').value=tr?.text??'';
        drawRoman(c);
        for(const b of document.querySelectorAll('[data-track]')) {
            b.classList.toggle('active',b.dataset.track===(project?.style?.track_mode||'original'));
            b.setAttribute('aria-pressed',String(b.dataset.track===(project?.style?.track_mode||'original')));
        }
        drawTranslationReview(c);
        $('lineReview').textContent=c?.karaoke?.note || (c?.words?.length ? 'Drag a word to change when it lights up.' : 'This line has no word timing yet.');
        $('text').value=c?.text||'';$('start').value=c?.start.toFixed(2)||'';$('end').value=c?.end.toFixed(2)||'';
        for(const node of document.querySelectorAll('[data-line-tools] textarea,[data-line-tools] input,[data-line-tools] button')) node.disabled=!c||busy;
        $('words').replaceChildren();
        growEditor();
        const lane=$('wordLane');lane.replaceChildren();lane.hidden=!c?.words?.length;
        if(c)for(const [index,w] of (c.words||[]).entries()){
            const block=document.createElement('button');block.type='button';block.className='wordTimingBlock';block.textContent=w.text;
            block.style.left=((w.start-c.start)/(c.end-c.start)*100)+'%';block.style.width=((w.end-w.start)/(c.end-c.start)*100)+'%';
            block.title='Drag center to move, edges to resize. Arrow keys move by 0.02 seconds.';
            block.onkeydown=act(event=>{if(!['ArrowLeft','ArrowRight'].includes(event.key))return;event.preventDefault();event.stopPropagation();
                const delta=event.key==='ArrowLeft'?-.02:.02;
                timingEdit(()=>{const a=w.start+delta,b=w.end+delta;if(a<(c.words[index-1]?.end??c.start)||b>(c.words[index+1]?.start??c.end))throw Error('Words must stay in order.');w.start=a;w.end=b;});});
            block.onpointerdown=event=>{
                if(busy)return;event.preventDefault();const rect=block.getBoundingClientRect(),area=lane.getBoundingClientRect();
                const mode=event.clientX-rect.left<8?'start':rect.right-event.clientX<8?'end':'move';
                const startX=event.clientX,a=w.start,b=w.end,min=c.words[index-1]?.end??c.start,max=c.words[index+1]?.start??c.end;
                let nextA=a,nextB=b;block.setPointerCapture(event.pointerId);
                block.onpointermove=e=>{const delta=(e.clientX-startX)/area.width*(c.end-c.start);
                    if(mode==='start')nextA=Math.max(min,Math.min(b-.01,a+delta));
                    else if(mode==='end')nextB=Math.min(max,Math.max(a+.01,b+delta));
                    else {nextA=Math.max(min,Math.min(max-(b-a),a+delta));nextB=nextA+b-a;}
                    block.style.left=((nextA-c.start)/(c.end-c.start)*100)+'%';block.style.width=((nextB-nextA)/(c.end-c.start)*100)+'%';};
                block.onpointerup=()=>{block.onpointermove=null;block.onpointerup=null;
                    timingEdit(()=>{w.start=nextA;w.end=nextB;c.karaoke={state:'edited',note:'Word timings adjusted. Listen to verify.'};});};
                block.onpointercancel=()=>{block.onpointermove=null;block.onpointerup=null;fillSelection();};
            };
            lane.append(block);
        }
        (c?.words||[]).forEach((w,i)=>{
            const row=document.createElement('div');row.className='word';
            const label=document.createElement('span');label.textContent=w.text;row.append(label);
            for(const k of ['start','end']) {
                const input=document.createElement('input');input.type='number';input.step='.01';input.value=w[k].toFixed(2);
                input.setAttribute('aria-label',`${w.text} ${k}`);input.disabled=busy;
                input.onchange=()=>timingEdit(()=>{c.words[i][k]=Number(input.value);c.karaoke={state:'edited',note:'Word timings edited — check while listening'};});
                row.append(input);
            }
            $('words').append(row);
        });
    }
    function snapTime(val, minBound, maxBound) {
        if(!$('snapTimeline')?.checked) return Math.max(minBound, Math.min(maxBound, val));
        const beats=CaptionTiming.detectBeats(project.peaks, project.duration);
        const targets=[0, project.duration, video.currentTime, ...beats, Math.round(val*4)/4];
        for(const t of targets) {
            if(t>=minBound && t<=maxBound && Math.abs(val-t)<0.08) return t;
        }
        return Math.max(minBound, Math.min(maxBound, val));
    }
    function drawTimeline() {
        if(!project?.duration || dragging) return;
        const timeline=$('timeline');const base=Math.max(400,$('timelineScroll').clientWidth);
        // Browsers stop drawing canvases wider than about 32,000 pixels.
        const width=Math.min(30000,base*(Number($('zoom').value)||1));
        timeline.style.width=width+'px';
        const ruler=$('timelineRuler');
        if(ruler){
            ruler.width=width;ruler.height=22;
            const rctx=ruler.getContext('2d');
            rctx.clearRect?.(0,0,width,22);
            const pxPerSec=width/Math.max(0.1,project.duration);
            const steps=[0.5,1,2,5,10,15,30,60,120];
            const majorStep=steps.find(s=>s*pxPerSec>=64)||120;
            const minorStep=majorStep/5;
            if(rctx.font!==undefined) rctx.font='11px "Segoe UI",system-ui,sans-serif';
            for(let t=0;t<=project.duration+0.0001;t+=minorStep){
                const px=Math.round(t/project.duration*width);
                const ratio=t/majorStep;
                const isMajor=Math.abs(ratio-Math.round(ratio))<0.01;
                rctx.fillStyle=isMajor?'rgba(255,255,255,0.6)':'rgba(255,255,255,0.2)';
                rctx.fillRect(px,isMajor?9:15,1,isMajor?13:7);
                if(isMajor && rctx.fillText){
                    rctx.fillStyle='#b4b6bc';
                    rctx.fillText(majorStep<1?fmt(t+.001):shortTime(t+.001),Math.min(width-42,px+4),10);
                }
            }
        }
        drawVideoLanes();
        drawAudioTrackLane(width);
        drawWaveform(width);
        drawCaptionLanes(width);
        placePlayhead();
    }
    function laneBlock(className,start,duration,text,pane,onOpen) {
        const block=document.createElement('button');block.type='button';block.className=className+(activePane===pane?' selected':'');
        block.style.left=(Math.max(0,start)/project.duration*100)+'%';
        block.style.width=(Math.min(project.duration-start,duration)/project.duration*100)+'%';
        block.textContent=text;block.title=text;
        block.onclick=()=>{onOpen?.();switchDock(pane);drawTimeline();};
        return block;
    }
    /** Clips as they will play, including changes that are not in the rendered video yet. */
    function plannedClips() {
        const total=project.duration,fixed=clipSequence.reduce((n,c)=>n+Math.max(0,Number(c.duration)||0),0);
        const autos=clipSequence.filter(c=>!(Number(c.duration)>0)).length;
        const auto=autos?Math.max(.2,total>fixed?(total-fixed)/autos:total/clipSequence.length):0;
        const plan=[];let t=0;
        do {
            for(const [index,c] of clipSequence.entries()) {
                if(t>=total-.05||plan.length>=60) break;
                const duration=Math.min(Number(c.duration)>0?Number(c.duration):auto,total-t);
                plan.push({index,start:t,duration,name:c.name||`Clip ${index+1}`});t+=duration;
            }
        } while($('comp_loop')?.checked&&!autos&&clipSequence.length&&t<total-.05&&plan.length<60);
        return plan;
    }
    function drawVideoLanes() {
        const lane=$('videoTrackLane'),extras=$('extrasLane');
        const pending=sequenceHasChanges(),assets=project.studio?.assets||{},cs=project.studio?.settings||{};
        const clips=clipSequence.length?plannedClips():[{index:0,start:0,duration:project.duration,name:assets.background?.file==='original.mp4'?project.name:'Plain colour'}];
        lane.replaceChildren(...clips.map(clip=>{
            const block=laneBlock('trackBlock'+(pending?' waiting':''),clip.start,clip.duration,clip.name,'video',()=>{selectedClip=clip.index;video.currentTime=Math.min(project.duration,clip.start+.01);});
            block.classList?.toggle('selected',activePane==='video'&&clip.index===selectedClip);
            if(clipSequence.length>1) addClipEdge(block,clip);
            return block;
        }));
        const top=[];
        if(compFilledSource!==null||project.studio) {
            const live=compFilledSource!==null?compositionSettings():cs;
            if(live.title_text&&live.title_duration>0) top.push(laneBlock('trackBlock extra',0,live.title_duration,live.title_text,'title'));
            if((assets.broll||$('compBroll')?.files?.length||$('compBrollLibrary')?.value)&&live.broll_duration>0) top.push(laneBlock('trackBlock extra',live.broll_start||0,live.broll_duration,'Picture on top','broll'));
            if((assets.sticker||selectedEmoji||$('stickerFile')?.files?.length)&&!clearStickerPending&&live.sticker_duration>0) top.push(laneBlock('trackBlock extra',live.sticker_start||0,live.sticker_duration,`Sticker ${selectedEmoji||''}`.trim(),'stickers'));
        }
        extras.replaceChildren(...top);
        extras.hidden=!top.length;$('extrasLabel').hidden=!top.length;
    }
    /** Dragging the right end of a clip sets how long it plays. */
    function addClipEdge(block,clip) {
        const edge=document.createElement('span');edge.className='edge right';edge.title='Drag to change how long this clip plays';block.append(edge);
        edge.onclick=e=>e.stopPropagation();
        edge.onpointerdown=e=>{
            if(busy)return;
            e.preventDefault();e.stopPropagation();dragging=true;edge.setPointerCapture?.(e.pointerId);
            const startX=e.clientX,width=$('timeline').clientWidth;let next=null;
            edge.onpointermove=ev=>{
                if(next===null&&Math.abs(ev.clientX-startX)<3)return;
                next=Math.round(Math.max(.2,Math.min(project.duration-clip.start,clip.duration+(ev.clientX-startX)/width*project.duration))*10)/10;
                block.style.width=(next/project.duration*100)+'%';
            };
            const finish=()=>{
                edge.onpointermove=edge.onpointerup=edge.onpointercancel=null;dragging=false;
                if(next!==null){checkpointSequence();clipSequence[clip.index].duration=next;}
                selectedClip=clip.index;switchDock('video');drawSequenceLists();
            };
            edge.onpointerup=finish;edge.onpointercancel=finish;
        };
    }
    function drawAudioTrackLane(width) {
        const lane=$('audioTrackLane');
        if(!lane||!project) return;
        lane.replaceChildren();
        const studio=project.studio;
        if(!studio) return;
        const cs=studio.settings||{};
        const assets=studio.assets||{};
        const dur=Math.max(0.1,Number(project.duration)||1);
        const musicPendingFile=$('musicFile')?.files?.[0];
        const musicLibPath=$('musicLibrary')?.value||'';
        const savedMusic=assets.music;
        const hasMusic=Boolean(musicPendingFile||musicLibPath||(savedMusic&&!clearMusicPending));
        if(hasMusic) {
            const mb=document.createElement('div');
            mb.className='audioBlock'+(activePane==='audio'?' selected':'');
            const off=Math.max(0,Number($('comp_music_offset')?.value??cs.music_offset??0)||0);
            const rawDur=Number($('comp_music_duration')?.value??cs.music_duration??0)||0;
            const spanDur=rawDur>0?Math.min(dur-off,rawDur):Math.max(0.25,dur-off);
            const mVol=Math.round(Number($('comp_music_volume')?.value??cs.music_volume??0.35)*100);
            const mName=musicPendingFile?`${musicPendingFile.name} (pending)`:musicLibPath?`${musicLibPath.split(/[\\/]/).pop()} (pending)`:savedMusic.file;
            mb.style.left=(Math.min(dur,off)/dur*100)+'%';
            mb.style.width=Math.max(4,Math.min(100,(spanDur/dur*100)))+'%';
            mb.title=`${mName}, volume ${mVol}%. Drag to change when it starts.`;
            mb.textContent=mName;
            mb.onpointerdown=e=>{
                if(busy) return;
                e.preventDefault();e.stopPropagation();
                const startX=e.clientX, origOffset=off;
                let moved=false;
                mb.setPointerCapture?.(e.pointerId);
                mb.onpointermove=ev=>{
                    const dx=ev.clientX-startX;
                    if(Math.abs(dx)>3) moved=true;
                    const next=Math.max(0,Math.min(Math.max(0,dur-0.25),Math.round((origOffset+(dx/Math.max(1,width))*dur)*10)/10));
                    mb.style.left=(next/dur*100)+'%';
                    mb.textContent=`${mName}, starts at ${next.toFixed(1)} s`;
                    if($('comp_music_offset')) $('comp_music_offset').value=next.toFixed(1);
                };
                const finish=()=>{
                    mb.onpointermove=null;mb.onpointerup=null;mb.onpointercancel=null;
                    if(!moved) switchDock('audio');
                    else if($('comp_music_offset')) $('comp_music_offset').dispatchEvent(new Event('change'));
                };
                mb.onpointerup=finish;
                mb.onpointercancel=finish;
            };
            lane.append(mb);
        }
        lane.hidden=!hasMusic;$('musicLabel').hidden=!hasMusic;
    }
    function drawWaveform(width) {
        const canvas=$('waveform'),height=36;canvas.width=width;canvas.height=height;
        const ctx=canvas.getContext('2d');ctx.fillStyle='#8f97b8';
        const peaks=project.peaks||[], max=Math.max(.01,...peaks);
        peaks.forEach((p,i)=>{const h=Math.max(1,p/max*(height-8));ctx.fillRect(i/peaks.length*width,(height-h)/2,Math.max(1,width/peaks.length),h);});
    }
    function drawCaptionLanes(width) {
        const lang=project.style?.translation_language||'en';
        const translations=[],twins=new Map();
        $('blocks').replaceChildren();
        project.cues.forEach((c,i)=>{
            const block=document.createElement('div');block.className='block'+(selected===i?' selected':'');block.textContent=c.text;block.title=c.text;
            block.style.left=c.start/project.duration*100+'%';block.style.width=(c.end-c.start)/project.duration*100+'%';
            for(const side of ['left','right']) {const edge=document.createElement('span');edge.className='edge '+side;block.append(edge);}
            block.onpointerdown=e=>{
                if(busy)return;
                e.preventDefault();video.pause();selected=i;switchDock('style');fillSelection();drawList();
                document.querySelectorAll('.block.selected,.trBlock.selected').forEach(n=>n.classList.remove('selected'));block.classList.add('selected');twins.get(i)?.classList.add('selected');
                const original=copy(c), x=e.clientX, side=e.target.classList.contains('left')?'start':e.target.classList.contains('right')?'end':'move';
                checkpoint();dragging=true;let moved=false;block.setPointerCapture(e.pointerId);
                const before=i?project.cues[i-1].end:0, after=i+1<project.cues.length?project.cues[i+1].start:project.duration;
                block.onpointermove=ev=>{
                    if(!moved&&Math.abs(ev.clientX-x)<3)return;
                    const delta=(ev.clientX-x)/width*project.duration;
                    if(side==='move') {
                        const rawStart=snapTime(original.start+delta, before, after-(original.end-original.start));
                        const shift=rawStart-original.start;
                        c.start=original.start+shift;c.end=original.end+shift;
                        c.words=original.words.map(w=>({...w,start:Math.max(c.start,Math.min(c.end,w.start+shift)),end:Math.max(c.start,Math.min(c.end,w.end+shift))}));
                        if(c.words.length){c.words[0].start=c.start;c.words[c.words.length-1].end=c.end;}
                    } else {
                        c[side]=side==='start'?snapTime(original.start+delta,before,original.end-.05):snapTime(original.end+delta,original.start+.05,after);
                        c.words=[];
                    }
                    block.style.left=c.start/project.duration*100+'%';block.style.width=(c.end-c.start)/project.duration*100+'%';
                    moved=true;twins.get(i).style.left=block.style.left;twins.get(i).style.width=block.style.width;
                    video.currentTime=side==='end'?Math.max(c.start,c.end-.02):c.start;drawCaption();
                };
                const end=()=>{dragging=false;block.onpointermove=null;block.onpointerup=null;block.onpointercancel=null;
                    if(moved)changed();else{history.pop();select(i);}};
                block.onpointerup=end;block.onpointercancel=end;
            };
            const state=CaptionTiming.translationState(c,lang,project.style);
            const twin=document.createElement('button');twin.type='button';twin.className='trBlock'+(selected===i?' selected':'')+(state.hasText?'':' empty')+(state.pending?' pending':'');
            twin.textContent=state.hasText?state.entry.text:'';twin.title=state.hasText?state.entry.text:'No translation yet';
            twin.style.left=block.style.left;twin.style.width=block.style.width;
            twin.onclick=()=>{switchDock('style');select(i);focusEnd('sideTranslationText');};
            twins.set(i,twin);translations.push(twin);
            $('blocks').append(block);
        });
        $('trBlocks').replaceChildren(...translations);
    }
    function placePlayhead() {
        const phPct=video.currentTime/Math.max(0.01,project.duration)*100;
        $('playhead').style.left=phPct+'%';
        if($('playheadBadge')){
            $('playheadBadge').textContent=fmt(video.currentTime);
            $('playheadBadge').style.left=phPct<4?'2px':'50%';
            $('playheadBadge').style.transform=phPct<4?'none':phPct>96?'translateX(-100%)':'translateX(-50%)';
        }
    }
    function drawDownloads() {
        $('downloads').replaceChildren();
        (project?.exports||[]).slice().reverse().forEach((name,i)=>{
            const link=document.createElement('a');link.href=media(name)+'?download=1';
            link.textContent=(name.startsWith('check_')?'5-second try-out ':'Video ')+(project.exports.length-i);
            $('downloads').append(link);
        });
        $('pastExports').hidden=!project?.exports?.length;
        const saved=project?.last_export_path||'';
        $('exportFolder').hidden=!saved;$('exportPath').textContent=saved?`Saved to ${saved}`:'';
    }
    $('openExported').onclick=$('openExportFolder').onclick=act(()=>api('/api/open_folder','POST',{path:project.last_export_path}));
    async function create(form) {
        await save();clearTimeout(uploadDraftTimer);await saveUploadDraft();
        video.pause();setBusy(true);say('Copying video and preparing your project…');
        try {
            const created=await api('/api/captions','POST',form);
            clearUploadInputs();project=created;dirty=false;history=[];future=[];selected=-1;
            video.removeAttribute?.('src');$('empty').hidden=false;$('empty').style.display='';
            $('getCaptions').hidden=false;switchDock('style');
            refresh();poll();
        }
        catch(e){setBusy(false);throw e;}
    }
    const selectedStock={song:null,composition:null};
    let activePane='style',selectedClip=0,savedComposition='';
    let clipSequence=[];
    let appliedSequence='[]';
    const sequenceHasChanges=()=>JSON.stringify(clipSequence)!==appliedSequence;
    let clipSequenceSource=null;
    function syncSequenceFromProject(force=false) {
        if(!project?.studio){clipSequence=[];clipSequenceSource=null;return;}
        const sig=`${project.id}:${project.source}`;
        if(!force && clipSequenceSource===sig) return;
        clipSequenceSource=sig;
        const savedSeq=project.studio.settings?.sequence||[];
        if(savedSeq.length) {
            clipSequence=savedSeq.map(item=>({
                asset:item.asset,
                name:item.name||project.studio.assets?.[item.asset]?.name||project.studio.assets?.[item.asset]?.file||item.asset,
                duration:Number(item.duration)||0,
                speed:Number(item.speed)||1,
                source_start:Number(item.source_start)||0
            }));
        } else if(project.studio.assets?.background) {
            const bg=project.studio.assets.background;
            clipSequence=[{
                asset:'background',
                name:bg.name||bg.provenance?.attribution||(bg.file==='original.mp4'?project.name:bg.file)||'Current video',
                duration:0,
                speed:1
            }];
        } else {
            clipSequence=[];
        }
        appliedSequence=JSON.stringify(clipSequence);
        const draft=readDraft('sequence');
        if(!force && draft?.source===project.source && Array.isArray(draft.clips))clipSequence=draft.clips;
    }
    function checkpointSequence() {
        history.push({_sequence:clipSequence.map(c=>({...c}))});
        if(history.length>80)history.shift();future=[];
    }
    function renderSequenceBox(container) {
        if(!container) return;
        container.replaceChildren();
        if(!clipSequence.length) {
            const hint=document.createElement('span');hint.className='hint';
            hint.textContent='No clips. The video shows a plain colour.';
            container.append(hint);
            return;
        }
        clipSequence.forEach((item,idx)=>{
            const pill=document.createElement('div');pill.className='seqItem'+(idx===selectedClip?' selected':'');

            // Row 1: Header (Badge, Title, Reorder Controls, Delete Button)
            const row1=document.createElement('div');row1.className='seqHeader';
            const num=document.createElement('span');num.className='seqBadge';num.textContent=String(idx+1);
            const name=document.createElement('span');name.className='seqName';name.textContent=item.name||`Clip ${idx+1}`;name.title=item.name||'';

            const actions=document.createElement('div');actions.className='seqActions';
            const leftBtn=document.createElement('button');leftBtn.type='button';leftBtn.className='seqIconBtn';leftBtn.textContent='◀';leftBtn.title='Move clip earlier';leftBtn.disabled=busy||idx===0;
            leftBtn.onclick=()=>{checkpointSequence();const tmp=clipSequence[idx-1];clipSequence[idx-1]=clipSequence[idx];clipSequence[idx]=tmp;drawSequenceLists();};
            const rightBtn=document.createElement('button');rightBtn.type='button';rightBtn.className='seqIconBtn';rightBtn.textContent='▶';rightBtn.title='Move clip later';rightBtn.disabled=busy||idx===clipSequence.length-1;
            rightBtn.onclick=()=>{checkpointSequence();const tmp=clipSequence[idx+1];clipSequence[idx+1]=clipSequence[idx];clipSequence[idx]=tmp;drawSequenceLists();};

            const delBtn=document.createElement('button');delBtn.type='button';delBtn.className='seqDelBtn';delBtn.textContent='✕';delBtn.title='Remove clip from sequence';delBtn.disabled=busy;
            delBtn.onclick=()=>{checkpointSequence();clipSequence.splice(idx,1);drawSequenceLists();};

            actions.append(leftBtn,rightBtn,delBtn);
            row1.append(num,name,actions);

            // Row 2: Duration & Playback Speed
            const row2=document.createElement('div');row2.className='seqControls';

            const durWrap=document.createElement('div');durWrap.className='seqField';
            const durIcon=document.createElement('span');durIcon.className='seqFieldIcon';durIcon.textContent='Length';
            const durInput=document.createElement('input');durInput.type='number';durInput.min='0';durInput.max='1200';durInput.step='0.5';
            durInput.value=String(item.duration||0);durInput.title='Clip duration in seconds (0 = Auto split song evenly)';durInput.disabled=busy;
            durInput.onchange=()=>{checkpointSequence();item.duration=Math.max(0,Number(durInput.value)||0);drawSequenceLists();};
            const durUnit=document.createElement('span');durUnit.className='seqFieldUnit';durUnit.textContent=(Number(item.duration)>0?'s':'s, auto');
            durWrap.append(durIcon,durInput,durUnit);

            const spdWrap=document.createElement('div');spdWrap.className='seqField';
            const spdIcon=document.createElement('span');spdIcon.className='seqFieldIcon';spdIcon.textContent='Speed';
            const spdSel=document.createElement('select');spdSel.className='seqSpeed';spdSel.title='Clip playback speed';spdSel.disabled=busy;
            [{l:'0.25× Slow',v:0.25},{l:'0.5× Slow',v:0.5},{l:'0.75×',v:0.75},{l:'1× Normal',v:1},{l:'1.25×',v:1.25},{l:'1.5×',v:1.5},{l:'2× Fast',v:2},{l:'4× Hyper',v:4}].forEach(o=>{
                const opt=new Option(o.l,String(o.v));
                if(Math.abs((Number(item.speed)||1)-o.v)<0.05) opt.selected=true;
                spdSel.add(opt);
            });
            spdSel.onchange=()=>{checkpointSequence();item.speed=Number(spdSel.value)||1;drawSequenceLists();};
            spdWrap.append(spdIcon,spdSel);

            const source=document.createElement('input');source.type='number';source.min='0';source.max='7200';source.step='.01';
            source.value=String(item.source_start||0);source.title='Source start (seconds)';source.setAttribute('aria-label','Source start (seconds)');source.disabled=busy;
            source.onchange=()=>{checkpointSequence();item.source_start=Math.max(0,Number(source.value)||0);drawSequenceLists();};
            const sourceRow=document.createElement('label');sourceRow.className='seqControls';sourceRow.textContent='Skip first (s)';source.style.width='80px';sourceRow.append(source);
            row2.append(durWrap,spdWrap);
            pill.append(row1,row2,sourceRow);
            container.append(pill);
        });
    }
    function drawSequenceLists() {
        if(project) {
            if(!clipSequence.some(c=>c.file))storeDraft('sequence',{source:project.source,clips:clipSequence});
        }
        scheduleUploadDraft();
        renderSequenceBox($('sequenceList'));
        syncApplyBar();
        drawTimeline();
    }
    let uploadDraftTimer=null,restoringUploads=false,selectedEmoji=null,clearStickerPending=false,clearMusicPending=false;
    let liveMusicBlobUrl=null,liveMusicBlobFile=null,liveMusicSourceKey='',auditioningMusic=false;
    const uploadInputIds=['compAudio','compBackground','compBroll','stickerFile','musicFile'];
    function liveMusicCfg(){
        return {
            mainVol: Number($('comp_volume')?.value ?? 1),
            musicVol: Number($('comp_music_volume')?.value ?? 0.35),
            start: Number($('comp_music_start')?.value ?? 0),
            offset: Number($('comp_music_offset')?.value ?? 0),
            duration: Number($('comp_music_duration')?.value ?? 0),
            fadeIn: Number($('comp_music_fade_in')?.value ?? 0),
            fadeOut: Number($('comp_music_fade_out')?.value ?? 0),
            loop: Boolean($('comp_music_loop')?.checked ?? true),
            ducking: Boolean($('comp_music_ducking')?.checked ?? true),
        };
    }
    function resolveLiveMusicSource(){
        if(clearMusicPending) return null;
        const pendingFile=$('musicFile')?.files?.[0];
        if(pendingFile){
            if(liveMusicBlobFile!==pendingFile){
                if(liveMusicBlobUrl && typeof URL!=='undefined' && URL.revokeObjectURL) URL.revokeObjectURL(liveMusicBlobUrl);
                liveMusicBlobFile=pendingFile;
                liveMusicBlobUrl=(typeof URL!=='undefined' && URL.createObjectURL) ? URL.createObjectURL(pendingFile) : '';
            }
            return {kind:'pending-file',url:liveMusicBlobUrl,label:pendingFile.name};
        }
        const pendingLib=$('musicLibrary')?.value||'';
        if(pendingLib){
            return {kind:'pending-lib',url:`/api/preview_file?path=${encodeURIComponent(pendingLib)}`,label:pendingLib.split(/[\\/]/).pop()};
        }
        const baked=project?.studio?.assets?.music?.file;
        if(baked){
            return {kind:'baked',url:media(baked),label:baked};
        }
        return null;
    }
    function stopAuditionMusic(){
        const audioEl=$('liveMusicAudio');
        if(auditioningMusic){
            auditioningMusic=false;
            audioEl?.pause?.();
        }
        if($('auditionMusicBtn')) $('auditionMusicBtn').textContent='Play song';
    }
    function isStageLiveMixEnabled(src){
        return Boolean(project && src && (src.kind==='pending-file'||src.kind==='pending-lib') && !project?.studio?.assets?.music && !auditioningMusic);
    }
    function syncLiveMusicAudioSource(src){
        const audioEl=$('liveMusicAudio');
        if(!audioEl) return;
        const nextUrl=src?.url||'';
        const nextKey=src?`${src.kind}:${nextUrl}`:'';
        if(liveMusicSourceKey!==nextKey){
            liveMusicSourceKey=nextKey;
            stopAuditionMusic();
            if(nextUrl){
                if(audioEl.getAttribute?.('src')!==nextUrl) audioEl.src=nextUrl;
            } else {
                audioEl.pause?.();
                audioEl.removeAttribute?.('src');
                liveMusicBlobFile=null;
                if(liveMusicBlobUrl && typeof URL!=='undefined' && URL.revokeObjectURL){
                    URL.revokeObjectURL(liveMusicBlobUrl);
                    liveMusicBlobUrl=null;
                }
            }
        }
        if($('auditionMusicBtn')) $('auditionMusicBtn').disabled=busy||!src;
    }
    function syncLiveMusicToVideo(forceSeek=false){
        const audioEl=$('liveMusicAudio'), badge=$('liveMusicPreviewBadge');
        const src=resolveLiveMusicSource();
        syncLiveMusicAudioSource(src);
        if(auditioningMusic){
            if(badge){badge.textContent='Playing the song';badge.classList.toggle('is-active',true);badge.classList.toggle('is-baked',false);}
            return;
        }
        if(!isStageLiveMixEnabled(src)){
            audioEl?.pause?.();
            try{video.volume=1;}catch(_){}
            if(badge){
                if(src?.kind==='baked' || (src && project?.studio?.assets?.music)){
                    badge.textContent='Baked in video · ▶ Audition / Apply';
                    badge.classList.toggle('is-baked',true);
                    badge.classList.toggle('is-active',false);
                } else {
                    badge.textContent='Standby';
                    badge.classList.toggle('is-baked',false);
                    badge.classList.toggle('is-active',false);
                }
            }
            return;
        }
        const state=CaptionTiming.computeLiveMusicState(video.currentTime||0, audioEl?.duration, liveMusicCfg(), project?.cues||[]);
        try{video.volume=state.videoVolume;}catch(_){}
        if(!audioEl || !state.active || video.paused){
            audioEl?.pause?.();
            if(badge){
                badge.textContent=state.active?'● Live Ready':'● Wait for offset';
                badge.classList.toggle('is-active',false);
                badge.classList.toggle('is-baked',false);
            }
            return;
        }
        try{audioEl.playbackRate=Number(video.playbackRate)||1;}catch(_){}
        try{audioEl.volume=state.musicVolume;}catch(_){}
        const cur=Number(audioEl.currentTime)||0;
        if(forceSeek || Math.abs(cur-state.targetTime)>0.14){
            try{audioEl.currentTime=state.targetTime;}catch(_){}
        }
        if(audioEl.paused){
            const p=audioEl.play?.();
            if(p && typeof p.catch==='function') p.catch(()=>{});
        }
        if(badge){
            badge.textContent=state.ducked?'🔉 Live Mix (Ducking)':'🔊 Live Mixing';
            badge.classList.toggle('is-active',true);
            badge.classList.toggle('is-baked',false);
        }
    }
    function syncMusicMixerUi(){
        const mainVol=Math.max(0,Number($('comp_volume')?.value??1)||0);
        const musicVol=Math.max(0,Number($('comp_music_volume')?.value??0.35)||0);
        const clipVol=Math.max(0,Number($('comp_background_volume')?.value??0)||0);
        if($('mixerMainVolRange')) $('mixerMainVolRange').value=String(mainVol);
        if($('mixerMainVolVal')) $('mixerMainVolVal').textContent=`${Math.round(mainVol*100)}%`;
        if($('mixerMusicVolRange')) $('mixerMusicVolRange').value=String(musicVol);
        if($('mixerMusicVolVal')) $('mixerMusicVolVal').textContent=`${Math.round(musicVol*100)}%`;
        if($('mixerClipVolRange')) $('mixerClipVolRange').value=String(clipVol);
        if($('mixerClipVolVal')) $('mixerClipVolVal').textContent=`${Math.round(clipVol*100)}%`;
        const pendingFile=$('musicFile')?.files?.[0];
        const pendingLib=$('musicLibrary')?.value||'';
        const savedMusic=project?.studio?.assets?.music;
        const badge=$('activeMusicBadge');
        if(badge) {
            badge.textContent=pendingFile?`${pendingFile.name} (not in the video yet)`
                :pendingLib?`${pendingLib.split(/[\\/]/).pop()} (not in the video yet)`
                :clearMusicPending?'Music will be removed'
                :savedMusic?savedMusic.file
                :'No music added.';
        }
        if($('clearMusicBtn')) $('clearMusicBtn').hidden=!(savedMusic||pendingFile||pendingLib)||clearMusicPending;
        const activeShape=$('comp_shape')?.value||project?.studio?.settings?.shape||'portrait';
        document.querySelectorAll('[data-shape-pill]').forEach(b=>b.classList.toggle('active',b.dataset.shapePill===activeShape));
        syncLiveMusicToVideo(false);
        syncApplyBar();
    }
    function clearUploadInputs(){
        stopAuditionMusic();
        selectedStock.composition=null;selectedEmoji=null;clearStickerPending=false;clearMusicPending=false;
        if($('activeStickerNotice'))$('activeStickerNotice').textContent='';
        if($('compStockNotice')){$('compStockNotice').hidden=true;$('compStockNotice').textContent='';}
        if($('snapFaceStatus'))$('snapFaceStatus').textContent='';
        for(const id of uploadInputIds)if($(id))$(id).value='';
        for(const id of ['compLibrary','compBrollLibrary','musicLibrary'])if($(id))$(id).value='';
        for(const id of ['compClear','compClearBroll'])if($(id))$(id).checked=false;
        syncMusicMixerUi();
    }
    function uploadDatabase(){return new Promise((resolve,reject)=>{
        const req=indexedDB.open('creator-upload-drafts',1);
        req.onupgradeneeded=()=>req.result.createObjectStore('projects');
        req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);
    });}
    async function saveUploadDraft(){
        if(!project||restoringUploads||typeof indexedDB==='undefined')return;
        const pid=project.id,source=project.source,files={};
        for(const id of uploadInputIds)files[id]=Array.from($(id)?.files||[]);
        const sequence=clipSequence.map(c=>({...c}));
        const selections={library:$('compLibrary').value,brollLibrary:$('compBrollLibrary').value,musicLibrary:$('musicLibrary')?.value||'',
            clear:$('compClear').checked,clearBroll:$('compClearBroll').checked,
            selectedEmoji,clearStickerPending,clearMusicPending,stockComposition:selectedStock.composition};
        const bytes=[...Object.values(files).flat(),...sequence.map(c=>c.file).filter(Boolean)].reduce((n,f)=>n+f.size,0);
        if(bytes>512*1024*1024)throw Error('Upload draft exceeds 512 MB. Apply the composition before switching projects to keep these uploads.');
        const db=await uploadDatabase();
        try{await new Promise((resolve,reject)=>{const tx=db.transaction('projects','readwrite');tx.objectStore('projects').put({source,files,sequence,selections},pid);tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);});}
        finally{db.close();}
    }
    function scheduleUploadDraft(){if(restoringUploads)return;clearTimeout(uploadDraftTimer);uploadDraftTimer=setTimeout(()=>saveUploadDraft().catch(e=>say(e.message||'Upload draft could not be stored. Keep this tab open or apply the composition before closing.',true)),500);}
    async function restoreUploadDraft(){
        if(!project||typeof indexedDB==='undefined')return;
        restoringUploads=true;const pid=project.id;
        try{const db=await uploadDatabase();let draft;
            try{draft=await new Promise((resolve,reject)=>{const req=db.transaction('projects').objectStore('projects').get(pid);req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);});}finally{db.close();}
            const submission=readDraft('composition-submission');
            if(project.id!==pid||!draft||(draft.source!==project.source&&draft.source!==submission?.source))return;
            for(const id of uploadInputIds){const files=draft.files?.[id]||[];if($(id)){const transfer=new DataTransfer();files.forEach(f=>transfer.items.add(f));$(id).files=transfer.files;}}
            $('compLibrary').value=draft.selections?.library||'';
            $('compBrollLibrary').value=draft.selections?.brollLibrary||'';
            if($('musicLibrary'))$('musicLibrary').value=draft.selections?.musicLibrary||'';
            $('compClear').checked=!!draft.selections?.clear;
            $('compClearBroll').checked=!!draft.selections?.clearBroll;
            selectedEmoji=draft.selections?.selectedEmoji||null;
            clearStickerPending=!!draft.selections?.clearStickerPending;
            clearMusicPending=!!draft.selections?.clearMusicPending;
            selectedStock.composition=draft.selections?.stockComposition||null;
            if($('activeStickerNotice')){
                const sf=$('stickerFile')?.files?.[0];
                $('activeStickerNotice').textContent=selectedEmoji?`Sticker: ${selectedEmoji}`:sf?`Sticker: ${sf.name}`:clearStickerPending?'Sticker removed.':'';
            }
            if($('compStockNotice')&&selectedStock.composition?.provenance?.attribution){
                $('compStockNotice').hidden=false;
                $('compStockNotice').textContent=`Added: ${selectedStock.composition.provenance.attribution}`;
            }
            if(draft.sequence.some(c=>c.file)){clipSequence=draft.sequence;drawSequenceLists();}
            syncMusicMixerUi();
        }catch{say('Could not restore uploaded draft files. Saved project media is still available.',true);}
        finally{restoringUploads=false;}
    }
    for(const id of ['compAudio','compBackground','compBroll','stickerFile'])$(id)?.addEventListener('change',()=>{scheduleUploadDraft();syncApplyBar();drawTimeline();});
    for(const id of ['compLibrary','compBrollLibrary','compClear','compClearBroll'])$(id)?.addEventListener('change',()=>{scheduleUploadDraft();syncApplyBar();drawTimeline();});
    $('musicFile')?.addEventListener('change',()=>{if($('musicFile')?.files?.length){clearMusicPending=false;if($('musicLibrary'))$('musicLibrary').value='';}scheduleUploadDraft();syncMusicMixerUi();drawTimeline();});
    $('musicLibrary')?.addEventListener('change',()=>{if($('musicLibrary')?.value){clearMusicPending=false;if($('musicFile'))$('musicFile').value='';}scheduleUploadDraft();syncMusicMixerUi();drawTimeline();});
    if($('auditionMusicBtn')) $('auditionMusicBtn').onclick=()=>{
        const src=resolveLiveMusicSource(), audioEl=$('liveMusicAudio');
        if(!src || !audioEl) return;
        syncLiveMusicAudioSource(src);
        if(auditioningMusic){
            stopAuditionMusic();
            syncLiveMusicToVideo(false);
            return;
        }
        video.pause();
        auditioningMusic=true;
        const cfg=liveMusicCfg();
        try{audioEl.currentTime=cfg.start;}catch(_){}
        try{audioEl.volume=Math.max(0.05,Math.min(1,cfg.musicVol));}catch(_){}
        const p=audioEl.play?.();
        if(p && typeof p.catch==='function') p.catch(()=>{});
        $('auditionMusicBtn').textContent='Stop song';
        syncLiveMusicToVideo(false);
    };
    if($('liveMusicAudio')){
        $('liveMusicAudio').addEventListener?.('ended',()=>{
            if(auditioningMusic){stopAuditionMusic();syncLiveMusicToVideo(false);}
        });
    }
    async function refreshLibraries() {
        const entries=await api('/api/gallery');
        const prevLib=$('library').value, prevComp=$('compLibrary').value, prevSong=$('songLibrary').value, prevBroll=$('compBrollLibrary').value, prevMusic=$('musicLibrary')?.value;
        const mediaItems=entries.filter(e=>['image','video'].includes(e.type)&&e.folder!=='Caption Projects');
        const audioItems=[
            ...entries.filter(e=>e.type==='audio'&&e.folder!=='Caption Projects'),
            ...entries.filter(e=>e.type==='video'&&e.folder!=='Caption Projects'),
        ];
        $('library').replaceChildren(new Option('Choose…',''),...entries.filter(e=>e.type==='video'&&e.folder!=='Caption Projects').map(e=>new Option(e.name,e.full_path)));
        $('compLibrary').replaceChildren(new Option('Keep current / choose clip…',''),...mediaItems.map(e=>new Option(e.name,e.full_path)));
        if($('seqLibrarySelect')) $('seqLibrarySelect').replaceChildren(new Option('Choose…',''),...mediaItems.map(e=>new Option(e.name,e.full_path)));
        $('compBrollLibrary').replaceChildren(new Option('Keep the current one',''),...mediaItems.map(e=>new Option(e.name,e.full_path)));
        $('songLibrary').replaceChildren(new Option('Plain colour',''),...mediaItems.map(e=>new Option(e.name,e.full_path)));
        if($('musicLibrary')) $('musicLibrary').replaceChildren(new Option('Choose…',''),...audioItems.map(e=>new Option(e.name,e.full_path)));
        const videos=entries.filter(e=>e.type==='video'&&e.folder!=='Caption Projects');
        $('downloadsSection').hidden=!videos.length;
        $('recentDownloads').replaceChildren(...videos.slice(0,8).map(e=>videoCard(e.name,e.folder||'',`/api/preview_file?path=${encodeURIComponent(e.full_path)}`,async()=>{const f=new FormData();f.append('path',e.full_path);await create(f);})));
        if(prevLib)$('library').value=prevLib;
        if(prevComp)$('compLibrary').value=prevComp;
        if(prevBroll)$('compBrollLibrary').value=prevBroll;
        if(prevSong)$('songLibrary').value=prevSong;
        if(prevMusic&&$('musicLibrary'))$('musicLibrary').value=prevMusic;
    }
    $('videoFile').onchange=act(async()=>{const file=$('videoFile').files[0];if(file){const f=new FormData();f.append('video',file);await create(f);}$('videoFile').value='';});
    $('newSong').onclick=()=>$('songDialog').showModal();
    $('cancelSong').onclick=()=>$('songDialog').close();
    $('createSong').onclick=act(async()=>{
        const song=$('songFile').files[0];if(!song)throw Error('Choose your song first.');
        const form=new FormData();form.append('audio',song);form.append('shape',$('songShape').value);form.append('color',$('songColor').value);form.append('visualizer',$('songVisualizer').checked);
        const bg=$('songBackground').files[0];
        if(bg)form.append('background',bg);
        else if($('songLibrary').value){
            form.append('background_path',$('songLibrary').value);
            if(selectedStock.song?.path===$('songLibrary').value && selectedStock.song?.provenance) form.append('stock_provenance',JSON.stringify(selectedStock.song.provenance));
        }
        $('createSong').disabled=true;
        try {await create(form);$('songDialog').close();} finally {$('createSong').disabled=false;}
    });
    // The audio visualizer lives only in the caption style (one visualizer, previewed live and exported as ASS bars).
    const compositionKeys=['shape','color','fit','x','y','blur','dim','overlay','opacity','zoom','brightness','contrast','saturation','video_filter','vignette','film_grain','sharpen','chromatic','background_speed','transition_in','transition_out','keyframe_end_x','keyframe_end_y','title_text','title_duration','broll_start','broll_duration','broll_x','broll_y','broll_scale','broll_opacity','broll_fade','sticker_start','sticker_duration','sticker_x','sticker_y','sticker_scale','sticker_opacity','sticker_fade','sticker_anim','start','end','offset','volume','fade_in','fade_out','noise_cancel','voice_isolation','audio_effect','background_volume','ducking','loop','background_start','background_duration','sequence_transition','sequence_transition_duration','music_volume','music_start','music_duration','music_offset','music_fade_in','music_fade_out','music_loop','music_ducking'];
    const compositionChecks=['loop','ducking','vignette','noise_cancel','voice_isolation','music_loop','music_ducking'], compositionStrings=['shape','color','fit','overlay','title_text','video_filter','audio_effect','sequence_transition','sticker_anim'];
    let previousComposition=null;
    function fillComposition(settings) {
        previousComposition=copy(settings);
        for(const key of compositionKeys) {
            const input=$('comp_'+key);
            if(!input) continue;
            if(compositionChecks.includes(key)) input.checked=!!settings[key];
            else if(key==='sticker_opacity' && settings[key]!==undefined) {
                const v=Number(settings[key]);
                input.value=String(Math.round(v>1?v:v*100));  // slider shows %, canonical value is 0-1
            }
            else if(settings[key]!==undefined) input.value=settings[key];
        }
        syncMusicMixerUi();
    }
    function compositionValue(key) {
        const input=$('comp_'+key);
        if(!input) return compositionChecks.includes(key)?false:compositionStrings.includes(key)?'':0;
        if(compositionChecks.includes(key)) return input.checked;
        if(compositionStrings.includes(key)) return input.value;
        if(key==='sticker_opacity') return Number(input.value)/100;
        return Number(input.value);
    }
    function compositionSettings() {
        return Object.fromEntries(compositionKeys.map(key=>[key,compositionValue(key)]));
    }
    const stickerKeys=['sticker_start','sticker_duration','sticker_x','sticker_y','sticker_scale','sticker_opacity','sticker_fade','sticker_anim'];
    function liveStickerSettings() {
        if(compFilledSource===null) return {};
        return Object.fromEntries(stickerKeys.filter(k=>$('comp_'+k)).map(k=>[k,compositionValue(k)]));
    }
    for(const key of stickerKeys) {
        const input=$('comp_'+key);
        if(input && input.addEventListener) input.addEventListener('input',()=>drawCaption());
    }
    /** Show the settings for what is selected: caption style, video, sound, or something being added. */
    function switchDock(name) {
        const changed=activePane!==name;
        activePane=name;
        document.body?.classList.toggle('other-pane',name!=='style');
        document.querySelectorAll('[data-dock-pane]').forEach(p=>p.classList.toggle('active',p.dataset.dockPane===name));
        if(changed) {const panes=document.querySelector('.panes');if(panes)panes.scrollTop=0;}
        if(name==='stock') {
            const shape=$('comp_shape').value||project?.studio?.settings?.shape;
            if(['portrait','landscape','square'].includes(shape)) $('stockOrientation').value=shape;
            syncStockKeyStatus();
        }
        if((name==='stickers'||name==='broll')&&project) {
            // A new sticker or picture starts at the red line and stays for a few seconds.
            const prefix=name==='stickers'?'comp_sticker_':'comp_broll_',has=project.studio?.assets?.[name==='stickers'?'sticker':'broll'];
            if(!has&&!(Number($(prefix+'duration').value)>0)) {$(prefix+'duration').value='4';$(prefix+'start').value=Math.max(0,Math.min(video.currentTime,project.duration-4)).toFixed(1);}
        }
        if(name==='title'&&project&&!(Number($('comp_title_duration').value)>0)) $('comp_title_duration').value='3';
    }
    document.querySelectorAll('[data-dock]').forEach(b=>{b.onclick=()=>{switchDock(b.dataset.dock);drawTimeline();};});
    /** One bar covers every change that needs the video to be rebuilt. */
    function compositionPending() {
        if(!project?.studio||compFilledSource===null) return false;
        const now=compositionSettings();
        if(!hasExtra('sticker')) for(const key of Object.keys(now)) if(key.startsWith('sticker_')) delete now[key];
        if(!hasExtra('broll')) for(const key of Object.keys(now)) if(key.startsWith('broll_')) delete now[key];
        if(!now.title_text) delete now.title_duration;
        const before=savedComposition?JSON.parse(savedComposition):now;
        return sequenceHasChanges()||clearStickerPending||clearMusicPending||Boolean(selectedEmoji)
            ||uploadInputIds.some(id=>$(id)?.files?.length)||['compLibrary','compBrollLibrary','musicLibrary'].some(id=>$(id)?.value)
            ||['compClear','compClearBroll'].some(id=>$(id)?.checked)
            ||Object.keys(now).some(key=>!(key in liveStyleKeys)&&now[key]!==before[key]);
    }
    const liveStyleKeys=Object.fromEntries(['video_filter','vignette','film_grain','sharpen','chromatic','noise_cancel','voice_isolation','audio_effect'].map(k=>[k,true]));
    const hasExtra=kind=>Boolean(project?.studio?.assets?.[kind]||(kind==='sticker'?selectedEmoji||$('stickerFile')?.files?.length:$('compBroll')?.files?.length||$('compBrollLibrary')?.value));
    function syncApplyBar() {
        const pending=compositionPending();
        $('applyBar').hidden=!pending;
        return pending;
    }
    function drawComposition() {
        const studio=project?.studio;
        $('restoreComposition').disabled=busy||!project?.composition_backup;
        $('restoreNarrationBtn').hidden=!project?.narration_backup;
        $('recoverEdits').disabled=busy||!readDraft('captions');
        if($('sequenceBar')) $('sequenceBar').hidden=!studio;
        syncSequenceFromProject(false);
        drawSequenceLists();
        if(studio && compFilledSource!==`${project.id}:${project.source}`) {
            compFilledSource=`${project.id}:${project.source}`;
            const draft=readDraft('composition');
            fillComposition(studio.settings);savedComposition=JSON.stringify(compositionSettings());
            if(draft?.source===project.source) fillComposition(draft.settings);
            const prov=studio.assets.background?.provenance;
            const broll=studio.assets.broll;
            const musicAsset=studio.assets.music;
            $('compositionAssets').textContent=[prov?`Video: ${prov.attribution} (${prov.license})`:'',musicAsset?`Music: ${musicAsset.file}`:'',broll?`Picture on top: ${broll.file}`:''].filter(Boolean).join('. ');
            $('alignStart').value=0;
            $('alignEnd').value=project.duration.toFixed(3);
            const lDraft=readDraft('lyrics');
            if(lDraft?.text) {
                $('lyrics').value=lDraft.text;
                if(lDraft.language)$('alignLanguage').value=lDraft.language;
                if(lDraft.start!==undefined)$('alignStart').value=lDraft.start;
                if(lDraft.end!==undefined)$('alignEnd').value=lDraft.end;
            } else $('lyrics').value='';
        }
        syncMusicMixerUi();
        document.querySelectorAll('[data-filter-pill]').forEach(b=>b.classList.toggle('active',b.dataset.filterPill===(project?.style?.video_filter||'none')));
        $('compositionSummary').textContent=(project?.missing_assets||[]).length?`Missing files: ${project.missing_assets.join(', ')}`:'';
        syncApplyBar();
    }
    for(const key of compositionKeys) if($('comp_'+key)) $('comp_'+key).onchange=()=>{
        if(!project)return;
        if(previousComposition){history.push({_composition:copy(previousComposition)});if(history.length>80)history.shift();future=[];}
        previousComposition=compositionSettings();storeDraft('composition',{source:project.source,settings:previousComposition});
        syncMusicMixerUi();drawCaption();drawTimeline();
    };
    // Number boxes and sliders show what they will do while you drag.
    document.querySelectorAll('.settingsPanel .slide input[id^="comp_"]').forEach(input=>input.addEventListener('input',()=>{syncRangeBadges();drawCaption();}));
    const bindMixerSlider=(rangeId,compId,valId)=>{
        if(!$(rangeId)||!$(compId)) return;
        $(rangeId).oninput=()=>{
            $(compId).value=$(rangeId).value;
            if($(valId)) $(valId).textContent=`${Math.round(Number($(rangeId).value)*100)}%`;
            drawTimeline();
            syncLiveMusicToVideo(false);
        };
        $(rangeId).onchange=()=>$(compId).dispatchEvent(new Event('change'));
    };
    bindMixerSlider('mixerMainVolRange','comp_volume','mixerMainVolVal');
    bindMixerSlider('mixerMusicVolRange','comp_music_volume','mixerMusicVolVal');
    bindMixerSlider('mixerClipVolRange','comp_background_volume','mixerClipVolVal');
    document.querySelectorAll('[data-shape-pill]').forEach(btn=>{
        btn.onclick=act(async()=>{
            const shape=btn.dataset.shapePill;
            if($('comp_shape')) {$('comp_shape').value=shape;$('comp_shape').dispatchEvent(new Event('change'));}
            document.querySelectorAll('[data-shape-pill]').forEach(b=>b.classList.toggle('active',b.dataset.shapePill===shape));
            if(project?.studio&&!busy) await applyCompositionChanges();
        });
    });
    if($('clearMusicBtn')) $('clearMusicBtn').onclick=()=>{
        if($('musicFile')) $('musicFile').value='';
        if($('musicLibrary')) $('musicLibrary').value='';
        clearMusicPending=true;
        scheduleUploadDraft();syncMusicMixerUi();drawTimeline();
        
    };
    $('resetCompositionDraft').onclick=()=>{
        if(!project?.studio)return;
        clearUploadInputs();fillComposition(project.studio.settings);syncSequenceFromProject(true);drawSequenceLists();storeDraft('composition',null);storeDraft('sequence',null);drawCaption();};
    async function finishCompositionSubmission() {
        const submitted=readDraft('composition-submission');
        if(!submitted||project.state==='busy')return;
        // A completed composition gets a new source; a failed job retains the old one.
        if(project.state==='ready'&&project.source!==submitted.source) {
            clearTimeout(uploadDraftTimer);
            if(submitted.full) {
                clearUploadInputs();storeDraft('composition',null);
            } else {
                if(submitted.full)clearUploadInputs();
                const draft=readDraft('composition');
                if(draft){draft.source=project.source;storeDraft('composition',draft);}
            }
            if(submitted.full){selectedEmoji=null;clearStickerPending=false;clearMusicPending=false;}
            storeDraft('sequence',null);
            syncSequenceFromProject(true);
            fillComposition(readDraft('composition')?.settings||project.studio.settings);
            history=[];future=[];
            await saveUploadDraft();
        }
        storeDraft('composition-submission',null);
    }
    async function applyCompositionChanges() {
        if(!project||busy)return;
        await save();stopAuditionMusic();video.pause();
        const settings=compositionSettings();
        const bg=$('compBackground').files[0];
        const libBg=$('compLibrary').value;
        const clearBg=$('compClear').checked||(clipSequence.length===0&&!bg&&!libBg);
        const uploadFiles=[];
        let seqPayload=[];
        if(!clearBg && !((bg||libBg) && clipSequence.length<=1 && clipSequence[0]?.asset==='background')) {
            seqPayload=clipSequence.map(item=>{
                const dur=Math.max(0,Number(item.duration)||0);
                const spd=Math.max(0.25,Math.min(4.0,Number(item.speed)||1));
                if(item.file) {
                    const idx=uploadFiles.length;
                    uploadFiles.push(item.file);
                    return {upload_index:idx,name:item.name,duration:dur,speed:spd,source_start:Number(item.source_start)||0};
                }
                if(item.path) {
                    return {path:item.path,name:item.name,duration:dur,speed:spd,source_start:Number(item.source_start)||0,...(item.provenance?{provenance:item.provenance}:{})};
                }
                return {asset:item.asset,name:item.name,duration:dur,speed:spd,source_start:Number(item.source_start)||0};
            });
        }
        settings.sequence=seqPayload;
        const form=new FormData();
        form.append('revision',project.revision);
        form.append('settings',JSON.stringify(settings));
        uploadFiles.forEach(f=>form.append('clip_files',f));
        if(bg)form.append('background',bg);
        else if(libBg){
            form.append('background_path',libBg);
            if(selectedStock.composition?.path===libBg && selectedStock.composition?.provenance) form.append('stock_provenance',JSON.stringify(selectedStock.composition.provenance));
        }
        const stickerFile=$('stickerFile')?.files?.[0]; if(stickerFile) form.append('sticker', stickerFile);

        if(selectedEmoji) form.append('emoji_sticker', selectedEmoji);
        form.append('clear_sticker', clearStickerPending);

        // A sticker or picture that was never chosen must not leave its timing behind.
        if(!hasExtra('sticker')||clearStickerPending) settings.sticker_duration=0;
        if(!hasExtra('broll')||$('compClearBroll').checked) settings.broll_duration=0;
        if(!settings.title_text) settings.title_duration=0;
        form.set?.('settings',JSON.stringify(settings));
        {
            const audio=$('compAudio').files[0],broll=$('compBroll').files[0];
            const music=$('musicFile')?.files?.[0],musicLib=$('musicLibrary')?.value||'';
            if(broll)form.append('broll',broll);
            else if($('compBrollLibrary').value)form.append('broll_path',$('compBrollLibrary').value);
            if(audio)form.append('audio',audio);
            if(music)form.append('music',music);
            else if(musicLib)form.append('music_path',musicLib);
            form.append('clear_broll',$('compClearBroll').checked);
            form.append('clear_music',clearMusicPending&&!music&&!musicLib);
        }
        form.append('clear_background',clearBg);
        $('applyComposition').disabled=true;
        try{
            // Keep retryable drafts until the background render actually succeeds.
            clearTimeout(uploadDraftTimer);await saveUploadDraft();
            storeDraft('composition',{source:project.source,settings});
            storeDraft('composition-submission',{source:project.source,full:true});
            project=await api(`/api/captions/${project.id}/composition`,'POST',form);
            dirty=false;
            refresh();poll();
        } finally {
            $('applyComposition').disabled=false;
        }
    }
    $('applyComposition').onclick=act(applyCompositionChanges);
    function handleClipUpload(input) {
        if(!input?.files?.length) return;
        checkpointSequence();
        Array.from(input.files).forEach(f=>clipSequence.push({file:f,name:f.name,duration:0}));
        const count=input.files.length;
        input.value='';
        drawSequenceLists();
        say(`Added ${count} clip${count===1?'':'s'}.`);switchDock('video');
    }
    if($('seqUploadInput')) $('seqUploadInput').onchange=()=>handleClipUpload($('seqUploadInput'));
    if($('seqLibrarySelect')) $('seqLibrarySelect').onchange=()=>{
        const sel=$('seqLibrarySelect');
        if(!sel.value) return;
        const opt=sel.selectedOptions[0];
        checkpointSequence();
        clipSequence.push({path:sel.value,name:opt?.textContent||sel.value,duration:0});
        sel.value='';
        drawSequenceLists();
        say(`Added ${opt?.textContent||'the clip'}.`);switchDock('video');
    };
    if($('seqEvenSplit')) $('seqEvenSplit').onclick=()=>{
        checkpointSequence();
        clipSequence.forEach(c=>{c.duration=0;});
        drawSequenceLists();
        say('Every clip now has the same length.');
    };
    function splitClipAtPlayhead() {
        if(!project) {
            say('Open a video project to split clips.', true);
            return;
        }
        if(!clipSequence.length) {
            syncSequenceFromProject(true);
        }
        if(!clipSequence.length) {
            say('No clips in sequence to split. Add clips or background first.', true);
            return;
        }
        const currTime = Number(video.currentTime) || 0;
        const totalDuration = Number(project.duration) || 0;
        if(currTime < 0.1 || currTime > totalDuration - 0.1) {
            say('Playhead must be inside the video to split (at least 0.1s from start/end).', true);
            return;
        }

        try {
            const split=CaptionTiming.splitSequence(clipSequence,totalDuration,currTime,project.studio.settings.loop);
            checkpointSequence();clipSequence=split;selectedClip=split.findIndex((c,i)=>split.slice(0,i+1).reduce((n,x)=>n+x.duration,0)>currTime);drawSequenceLists();switchDock('video');drawTimeline();
            say('Clip split.');
        } catch(error) { say(error.message,true); }

    }
    if($('splitClip')) $('splitClip').onclick=()=>splitClipAtPlayhead();
    if($('seqSyncBeats')) $('seqSyncBeats').onclick=()=>{
        if(!project?.duration || clipSequence.length < 2) {
            say('Add at least 2 clips to sequence to cut to the beat.', true);
            return;
        }
        const beats = CaptionTiming.detectBeats(project.peaks, project.duration);
        if(!beats || !beats.length) {
            say('No distinct beat peaks detected in this audio. Using even split instead.', true);
            return;
        }
        const K = clipSequence.length;
        const D = project.duration;
        let lastCut = 0;
        for (let j = 1; j < K; j++) {
            const ideal = (j * D) / K;
            const minTime = lastCut + 0.35;
            const maxTime = D - 0.35 * (K - j);
            const candidates = beats.filter(b => b >= minTime && b <= maxTime);
            let chosen = ideal;
            if (candidates.length > 0) {
                chosen = candidates.reduce((prev, curr) => Math.abs(curr - ideal) < Math.abs(prev - ideal) ? curr : prev);
            }
            chosen = Math.round(chosen * 100) / 100;
            const dur = Math.round((chosen - lastCut) * 100) / 100;
            clipSequence[j - 1].duration = dur;
            lastCut = chosen;
        }
        clipSequence[K - 1].duration = Math.max(0.1, Math.round((D - lastCut) * 100) / 100);
        drawSequenceLists();
        say('Clips now change on the beat.');
    };



    document.querySelectorAll('.emojiBtn').forEach(btn => {
        btn.onclick = () => {
            selectedEmoji = btn.dataset.emoji;
            clearStickerPending = false;
            if ($('activeStickerNotice')) $('activeStickerNotice').textContent = `Sticker: ${selectedEmoji}`;
            scheduleUploadDraft();
            if ($('stickerFile')) $('stickerFile').value = '';
            // Auto-align AR face target based on prop category
            if ($('snapTarget')) {
                if (selectedEmoji === '🕶️') $('snapTarget').value = 'eyes';
                else if (['👑','😇','🐶','🐱','🐰'].includes(selectedEmoji)) $('snapTarget').value = 'head';
                else if (['🎭','💖'].includes(selectedEmoji)) $('snapTarget').value = 'center';
            }
            syncApplyBar();drawTimeline();drawCaption();
        };
    });
    if ($('snapToFaceBtn')) {
        $('snapToFaceBtn').onclick = act(async () => {
            if (!project) return;
            const target = $('snapTarget')?.value || 'head';
            if ($('snapFaceStatus')) $('snapFaceStatus').textContent = '🎯 Detecting face in video with OpenCV…';
            const data = await api(`/api/captions/${project.id}/track-face`, 'POST', {
                time: video.currentTime || 0,
                target: target
            });
            if (data.found) {
                if ($('comp_sticker_x')) $('comp_sticker_x').value = data.x;
                if ($('comp_sticker_y')) $('comp_sticker_y').value = data.y;
                if ($('comp_sticker_scale')) $('comp_sticker_scale').value = Math.max(10, Math.min(80, data.scale));
                if ($('comp_sticker_duration') && Number($('comp_sticker_duration').value) <= 0) {
                    $('comp_sticker_duration').value = '4';
                    $('comp_sticker_start').value = Math.max(0, video.currentTime).toFixed(1);
                }
                const msg = `🎯 Sticker placed on the face (${target}) found at ${data.time}s — ${data.x}%, ${data.y}%, scale ${data.scale}%. It stays at this spot.`;
                if ($('snapFaceStatus')) $('snapFaceStatus').textContent = msg;
                say(msg);
                drawCaption();
            } else {
                const msg = data.message || 'No face detected around this timestamp.';
                if ($('snapFaceStatus')) $('snapFaceStatus').textContent = `⚠️ ${msg}`;
                say(msg, true);
            }
        });
    }
    if ($('stickerFile')) {
        $('stickerFile').onchange = () => {
            const f = $('stickerFile').files[0];
            if (f) {
                selectedEmoji = null;
                clearStickerPending = false;
                if ($('activeStickerNotice')) $('activeStickerNotice').textContent = `Sticker: ${f.name}`;
                drawCaption();
            }
        };
    }
    if ($('clearStickerBtn')) {
        $('clearStickerBtn').onclick = () => {
            selectedEmoji = null;
            clearStickerPending = true;
            if ($('activeStickerNotice')) $('activeStickerNotice').textContent = 'Sticker removed.';
            scheduleUploadDraft();
            if ($('comp_sticker_duration')) $('comp_sticker_duration').value = '0';
            syncApplyBar();drawTimeline();drawCaption();
        };
    }
    async function syncStockKeyStatus() {
        try {
            const prov=$('stockProvider').value;
            if(prov==='youtube'||prov==='mixkit') {
                $('stockKeySummary').textContent='No key needed';
                if($('stockKeyDetails')) $('stockKeyDetails').open=false;
                return;
            }
            const keys=await api('/api/captions/stock/keys');
            $('stockKeySummary').textContent=keys[prov]?'API key saved':'This site needs a free API key';
            if($('stockKeyDetails')) $('stockKeyDetails').open=!keys[prov];
        } catch {}
    }
    $('stockProvider').onchange=syncStockKeyStatus;
    $('saveStockKey').onclick=act(async()=>{
        const prov=$('stockProvider').value, key=$('stockApiKey').value.trim();
        await api('/api/captions/stock/keys','POST',{[prov]:key});
        $('stockApiKey').value='';
        await syncStockKeyStatus();
        $('stockStatus').textContent=key?`${prov.toUpperCase()} API key saved locally.`:`${prov.toUpperCase()} API key cleared.`;
    });
    async function runStockSearch() {
        $('stockStatus').textContent='Searching…';
        $('stockSearch').disabled=true;
        try {
            const payload={
                provider:$('stockProvider').value,
                kind:$('stockKind').value,
                orientation:$('stockOrientation').value,
                max_duration:Number($('stockMaxDuration').value||0),
                query:$('stockQuery').value,
                api_key:$('stockApiKey').value.trim()
            };
            const data=await api('/api/captions/stock/search','POST',payload);
            if(payload.api_key){$('stockApiKey').value='';syncStockKeyStatus();}
            const grid=$('stockResults');grid.replaceChildren();
            if(!data.results?.length){$('stockStatus').textContent='Nothing found. Try another word or shape.';return;}
            $('stockStatus').textContent=`${data.results.length} found. Point at one to play it.`;
            data.results.forEach(item=>{
                const card=document.createElement('div');card.className='stockCard';
                if(item.kind==='video' && item.provider!=='youtube') {
                    const vid=document.createElement('video');
                    vid.src=item.download_url;vid.poster=item.preview_url;vid.muted=true;vid.loop=true;vid.playsInline=true;vid.preload='none';
                    vid.onmouseenter=()=>vid.play?.().catch(()=>{});
                    vid.onmouseleave=()=>{vid.pause?.();};
                    card.append(vid);
                } else {
                    const img=document.createElement('img');img.src=item.preview_url;img.alt=item.title;img.loading='lazy';
                    card.append(img);
                }
                const title=document.createElement('strong');title.textContent=item.title;title.style.fontSize='12px';
                const meta=document.createElement('small');
                const link=document.createElement('a');link.href=item.source_url;link.target='_blank';link.rel='noopener noreferrer';link.textContent=item.attribution;
                meta.append(link, ` · ${item.width}×${item.height} · ${item.license}`);
                const useBtn=document.createElement('button');useBtn.type='button';useBtn.className='primary';useBtn.textContent='Add';
                let addedCount=0;
                useBtn.onclick=act(async()=>{
                    useBtn.disabled=true;useBtn.textContent='Downloading…';
                    try {
                        const saved=await api('/api/captions/stock/download','POST',item);
                        await refreshLibraries();
                        selectedStock.composition=saved;
                        checkpointSequence();clipSequence.push({path:saved.path,name:saved.name,duration:0,provenance:saved.provenance});
                        addedCount++;
                        drawSequenceLists();
                        say(`Added ${saved.name} (${saved.provenance.attribution}).`);
                    } finally {
                        useBtn.disabled=false;
                        useBtn.textContent=addedCount?'Added. Add again':'Add';
                    }
                });
                card.append(title,meta,useBtn);grid.append(card);
            });
        } finally {$('stockSearch').disabled=false;}
    }
    $('stockSearch').onclick=act(runStockSearch);
    $('stockQuery').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('stockSearch').click();}};
    async function grabSocialClip(inputEl, btnEl) {
        const url=(inputEl?.value||'').trim();
        if(!url) throw Error('Paste a TikTok, Instagram Reel, or YouTube Short URL first.');
        const origText=btnEl.textContent;
        btnEl.disabled=true; btnEl.textContent='Getting it…';
        say('Downloading the clip…');
        try {
            const saved=await api('/api/captions/stock/grab-url','POST',{url});
            inputEl.value='';
            await refreshLibraries();
            if(project?.studio) {
                checkpointSequence();clipSequence.push({path:saved.path,name:saved.title||saved.name,duration:0});
                drawSequenceLists();
                say(`Added ${saved.title||saved.name}.`);switchDock('video');
            } else {
                if(![...$('songLibrary').options].some(o=>o.value===saved.path)) $('songLibrary').append(new Option(saved.name,saved.path));
                $('songLibrary').value=saved.path;
                say(`Saved ${saved.title||saved.name} to your downloads.`);
            }
        } finally {
            btnEl.disabled=false; btnEl.textContent=origText;
        }
    }
    if($('grabClipBtn')) $('grabClipBtn').onclick=act(()=>grabSocialClip($('grabClipUrl'),$('grabClipBtn')));
    if($('grabClipUrl')) $('grabClipUrl').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('grabClipBtn').click();}};

    $('restoreComposition').onclick=act(async()=>{
        if(!project||!confirm('Restore the previous composition and its captions? The current version will become the restore point.'))return;
        await save();video.pause();project=await api(`/api/captions/${project.id}/restore-composition`,'POST',{revision:project.revision});history=[];future=[];selected=0;mountVideo();refresh();
    });
    $('duplicateProject').onclick=act(async()=>{
        if(!project)return;await save();video.pause();
        const data=await api(`/api/captions/${project.id}/duplicate`,'POST',{revision:project.revision});await load(data.id);
    });
    $('recoverEdits').onclick=act(()=>{
        const draft=readDraft('captions');if(!draft)return;
        if(!confirm('Recover this browser’s unsaved caption draft? Review it before saving; it may be older than your current project.'))return;
        CaptionTiming.validate(draft.data.cues,project.duration);checkpoint();Object.assign(project,draft.data);selected=0;changed();refresh();
    });
    $('openLibrary').onclick=act(async()=>{if(!$('library').value)throw Error('Choose a library video.');const f=new FormData();f.append('path',$('library').value);await create(f);});
    $('projects').onchange=act(async()=>{if($('projects').value)await load($('projects').value);});
    $('reload').onclick=act(async()=>{if(!project)return;if(dirty&&!confirm('Discard unsaved edits and reload the saved project?'))return;dirty=false;await load(project.id);});
    $('save').onclick=act(save);
    /** Pausing right after pressing Play rejects the play promise; that is not an error worth showing. */
    async function startVideo() {
        try {await video.play();} catch(error) {if(error.name!=='AbortError') throw error;}
    }
    $('play').onclick=act(async()=>{if(video.paused)await startVideo();else video.pause();});
    video.onplay=()=>{$('play').textContent='Pause';stopAuditionMusic();syncLiveMusicToVideo(true);};
    video.onpause=()=>{$('play').textContent='Play';syncLiveMusicToVideo(false);};
    video.addEventListener?.('seeking',()=>syncLiveMusicToVideo(true));
    video.addEventListener?.('seeked',()=>syncLiveMusicToVideo(true));
    video.addEventListener?.('ratechange',()=>syncLiveMusicToVideo(false));
    video.addEventListener?.('ended',()=>syncLiveMusicToVideo(false));
    $('speed').onchange=()=>{video.playbackRate=Number($('speed').value);syncLiveMusicToVideo(false);};
    function syncSafeGuides(source='select') {
        const safe=$('safe'), preset=$('safePreset'), guides=$('guides'), label=$('safeZoneLabel');
        if(!guides) return;
        let mode=preset?preset.value:(safe?.checked?'tiktok':'off');
        if(source==='checkbox'){
            mode=safe?.checked?(mode==='off'?'tiktok':mode):'off';
            if(preset) preset.value=mode;
        } else if(safe){
            safe.checked=mode!=='off';
        }
        guides.hidden=mode==='off';
        guides.setAttribute('data-safe-mode',mode);
        if(label) label.textContent=mode==='shorts'?'YouTube Shorts Safe Zone':mode==='frame'?'10% Broadcast Safe Area':'TikTok / Reels Safe Zone';
    }
    $('safe').onchange=()=>syncSafeGuides('checkbox');
    if($('safePreset')) $('safePreset').onchange=()=>syncSafeGuides('select');
    function bindTimelineScrub(el) {
        if(!el) return;
        el.onpointerdown=e=>{
            if(!project?.duration||busy) return;
            e.preventDefault();e.stopPropagation();video.pause();
            const scrub=ev=>{
                const rect=$('timeline').getBoundingClientRect();
                if(!rect.width) return;
                const frac=Math.max(0,Math.min(1,(ev.clientX-rect.left)/rect.width));
                video.currentTime=frac*project.duration;
                drawCaption();
            };
            el.setPointerCapture?.(e.pointerId);
            scrub(e);
            el.onpointermove=scrub;
            const done=()=>{el.onpointermove=null;el.onpointerup=null;el.onpointercancel=null;};
            el.onpointerup=done;
            el.onpointercancel=done;
        };
    }
    for(const id of ['timelineRuler','soundLane']) bindTimelineScrub($(id));
    // An empty spot on any other lane moves the playhead too.
    for(const id of ['blocks','trBlocks','videoTrackLane','extrasLane','audioTrackLane']) if($(id)) $(id).onclick=e=>{
        if(e.target!==e.currentTarget||!project)return;
        const rect=e.currentTarget.getBoundingClientRect();video.currentTime=(e.clientX-rect.left)/rect.width*project.duration;
    };
    bindTimelineScrub($('playheadBadge'));
    function tick() {
        if(project){
            if($('loop').checked && current() && !video.paused && (video.currentTime>=current().end || video.currentTime<current().start))video.currentTime=current().start;
            $('time').textContent=shortTime(video.currentTime)+' / '+shortTime(project.duration);
            placePlayhead();followPlayback();
            drawCaption();placeCaptionHandle();
            syncLiveMusicToVideo(false);
        }
        requestAnimationFrame(tick);
    }
    document.querySelectorAll('.settingsPanel input[type="range"]').forEach(inp=>{
        if(inp.nextElementSibling?.classList?.contains('rangeVal')) return;
        const span=document.createElement('span');
        span.className='rangeVal';
        span.textContent=rangeBadgeText(inp.id, inp.value);
        inp.insertAdjacentElement?.('afterend', span);
    });
    for(const key of styleKeys) {
        const updateStyle=()=>{
            if(!project||busy)return;
            const scoped=new Set(['font','size','color','highlight','outline','outline_color','shadow','shadow_color','position','background','background_color','background_opacity','word_box','alignment','horizontal','box_width','line_spacing','letter_spacing','box_padding','box_radius','translation_size','translation_color','translation_gap','animation','glow']);
            const val=styleChecks.includes(key)?$(key).checked:styleNumbers.includes(key)?Number($(key).value):$(key).value;
            const selectedScope=$('styleScope').value==='selected'&&current()&&scoped.has(key);
            const previous=selectedScope?(current().style_override?.[key]??project.style[key]):project.style[key];
            syncRangeBadges();
            if(previous===val)return;
            edit(()=>{
            if(['line_spacing','letter_spacing','box_width','horizontal','alignment','box_padding','box_radius','translation_size','translation_color','translation_gap'].includes(key)){project.style.layout_enabled=true;$('layout_enabled').checked=true;}
            if($('styleScope').value==='selected'&&current()&&scoped.has(key)){current().style_override??={};current().style_override[key]=val;}
            else project.style[key]=val;
            const compMirror=key.startsWith('visualizer')?null:$('comp_'+key);
            if(compMirror) {if(styleChecks.includes(key))compMirror.checked=!!val;else compMirror.value=val;}
            if(key==='video_filter') document.querySelectorAll('[data-filter-pill]').forEach(b=>b.classList.toggle('active',b.dataset.filterPill===val));
            if(key==='animation') triggerAnimationPreview(val);
            },false);
            // The list and timeline show the translation in the chosen language.
            if(key==='translation_language'||key==='track_mode'||key==='romanize'){drawList();drawTimeline();fillSelection();}
        };
        $(key).oninput=updateStyle; $(key).onchange=updateStyle;
    }
    /** The corner handle on the caption: drag it to make the text bigger or smaller. */
    const sizeHandle=$('captionHandle');
    function captionBox() {
        const box=$('caption');
        if(!box?.textContent||!document.createRange) return null;
        const range=document.createRange();range.selectNodeContents(box);
        const r=range.getBoundingClientRect();return r.width?r:null;
    }
    function placeCaptionHandle() {
        if(!sizeHandle) return;
        const box=project&&!busy&&video.paused?captionBox():null;
        sizeHandle.hidden=!box;
        if(!box) return;
        const stage=$('stage').getBoundingClientRect();
        sizeHandle.style.left=Math.min(stage.width-9,box.right-stage.left+6)+'px';
        sizeHandle.style.top=Math.min(stage.height-9,box.bottom-stage.top+4)+'px';
    }
    if(sizeHandle) sizeHandle.onpointerdown=event=>{
        const box=captionBox();if(!box||busy)return;
        event.preventDefault();event.stopPropagation();sizeHandle.setPointerCapture?.(event.pointerId);
        const cx=(box.left+box.right)/2,cy=(box.top+box.bottom)/2,reach=e=>Math.hypot(e.clientX-cx,e.clientY-cy);
        const from=Math.max(12,reach(event)),oneLine=$('styleScope').value==='selected'&&current(),before=snapshot();
        const base=key=>Number((oneLine?current().style_override?.[key]:undefined)??project.style[key]);
        const sizes={size:base('size'),translation_size:base('translation_size')||3.5};
        let moved=false;
        sizeHandle.onpointermove=e=>{
            const scale=reach(e)/from;moved=true;
            const target=oneLine?(current().style_override??={}):project.style;
            for(const key of Object.keys(sizes)) {
                target[key]=Math.round(Math.max(2,Math.min(12,sizes[key]*scale))*4)/4;
                if($(key)) $(key).value=target[key];
            }
            syncRangeBadges();drawCaption();
        };
        const finish=()=>{sizeHandle.onpointermove=sizeHandle.onpointerup=sizeHandle.onpointercancel=null;if(moved){history.push(before);future=[];changed();}};
        sizeHandle.onpointerup=finish;sizeHandle.onpointercancel=finish;
    };
    let positionMode=false;
    $('placeCaption').onclick=()=>{positionMode=!positionMode;$('placeCaption').textContent=positionMode?'Click or drag on the preview…':'Place text on preview';};
    $('stage').addEventListener('pointerdown',event=>{
        const onCaption=$('caption')&&(event.target===$('caption')||$('caption').contains?.(event.target));
        if((!positionMode&&!onCaption)||!project||busy)return;
        event.preventDefault();video.pause();
        const before=snapshot(),rect=$('stage').getBoundingClientRect();
        const startClientX=event.clientX,startClientY=event.clientY;
        const baseTarget=$('styleScope').value==='selected'&&current()?(current().style_override||{}):project.style;
        const startH=Number(baseTarget.horizontal??project.style.horizontal??50);
        const startP=Number(baseTarget.position??project.style.position??85);
        const directDrag=!positionMode&&onCaption;
        const guideX=$('snapGuideX'),guideY=$('snapGuideY'),hud=$('dragCoordHud');
        const update=e=>{
            let x=directDrag?(startH+(e.clientX-startClientX)/rect.width*100):((e.clientX-rect.left)/rect.width*100);
            let y=directDrag?(startP+(e.clientY-startClientY)/rect.height*100):((e.clientY-rect.top)/rect.height*100);
            const snapX=Math.abs(x-50)<2;
            if(snapX)x=50;
            const snapY50=Math.abs(y-50)<2,snapY85=Math.abs(y-85)<1.5;
            if(snapY50)y=50;else if(snapY85)y=85;
            const target=$('styleScope').value==='selected'&&current()?(current().style_override??={}):project.style;
            target.horizontal=Math.round(Math.max(2,Math.min(98,x)));
            target.position=Math.round(Math.max(10,Math.min(95,y)));
            project.style.layout_enabled=true;
            if($('layout_enabled'))$('layout_enabled').checked=true;
            if(guideX){guideX.hidden=!snapX;guideX.style.left='50%';}
            if(guideY){guideY.hidden=!(snapY50||snapY85);guideY.style.top=(snapY50?50:85)+'%';}
            if(hud){hud.hidden=false;hud.textContent=`X ${target.horizontal}% · Y ${target.position}%`;}
            drawCaption();
        };
        const hideHud=()=>{if(guideX)guideX.hidden=true;if(guideY)guideY.hidden=true;if(hud)hud.hidden=true;};
        $('stage').setPointerCapture?.(event.pointerId);update(event);
        $('stage').onpointermove=update;
        $('stage').onpointerup=()=>{$('stage').onpointermove=null;$('stage').onpointerup=null;$('stage').onpointercancel=null;hideHud();history.push(before);future=[];changed();positionMode=false;$('placeCaption').textContent='Place text on preview';refresh();};
        $('stage').onpointercancel=()=>{$('stage').onpointermove=null;$('stage').onpointerup=null;$('stage').onpointercancel=null;hideHud();Object.assign(project,before);refresh();};
    });
    $('styleScope').onchange=()=>fillSelection();
    $('clearLineStyle').onclick=()=>{if(current())edit(()=>{delete current().style_override;});};
    document.querySelectorAll('[data-filter-pill]').forEach(b=>{
        b.onclick=()=>{
            if(!project||busy) return;
            $('video_filter').value=b.dataset.filterPill;
            $('video_filter').onchange();
        };
    });
    const presetReset={outline:2,outline_color:'#000000',shadow:0,shadow_color:'#000000',background:false,background_color:'#0a0c14',background_opacity:78,karaoke:false,cumulative:false,word_pop:false,word_box:false,animation:'none',glow:0};
    const presets={
        hormozi_box:{font:'Montserrat',size:6.4,color:'#ffffff',highlight:'#ffe600',outline:3.2,outline_color:'#000000',shadow:2.5,shadow_color:'#000000',position:78,karaoke:true,word_pop:true,word_box:true,animation:'bounce'},
        opus_emerald:{font:'Montserrat',size:6.0,color:'#ffffff',highlight:'#10b981',outline:3.0,outline_color:'#05070b',shadow:2,shadow_color:'#000000',position:80,karaoke:true,word_pop:true,word_box:true,animation:'pop'},
        holo_glass:{font:'Roboto',size:5.0,color:'#f8fafc',highlight:'#38bdf8',outline:0,shadow:1.5,shadow_color:'#020617',position:84,background:true,background_color:'#0f172a',background_opacity:72,karaoke:true,word_box:false,animation:'blur_in',glow:3},
        cyber_mirror:{font:'Montserrat',size:5.6,color:'#f5d0fe',highlight:'#22d3ee',outline:2.4,outline_color:'#1e1b4b',shadow:2,shadow_color:'#090a0f',position:80,karaoke:true,cumulative:true,word_pop:true,animation:'pop',glow:7},
        mrbeast_bold:{font:'Montserrat',size:6.8,outline:3.8,position:78,background:false,karaoke:true,cumulative:false,word_pop:true,animation:'pop',color:'#ffe600',highlight:'#ffffff'},
        cyberpunk_neon:{font:'Montserrat',size:5.5,outline:2.8,position:82,background:false,karaoke:true,cumulative:true,word_pop:true,animation:'typewriter',glow:8,color:'#00f0ff',highlight:'#ff0055'},
        frosted_vlog:{font:'Roboto',size:4.6,outline:0,position:86,background:true,karaoke:true,cumulative:false,word_pop:false,animation:'fade',color:'#f8f9fa',highlight:'#a5f3fc'},
        sunset_glow:{font:'Montserrat',size:5.4,outline:2.2,position:80,background:false,karaoke:true,cumulative:true,word_pop:true,animation:'slide_up',glow:6,color:'#ffffff',highlight:'#ff7b54'},
        neon_karaoke:{font:'Montserrat',size:5.5,outline:2.5,position:82,background:false,karaoke:true,cumulative:true,word_pop:true,color:'#ffffff',highlight:'#00f5d4'},
        cinematic_clean:{font:'Roboto',size:4.5,outline:1.5,position:88,background:true,karaoke:true,cumulative:false,word_pop:false,color:'#f8f9fa',highlight:'#ffd166'},
        bold_pop:{font:'Montserrat',size:6.5,outline:3.5,position:78,background:false,karaoke:true,cumulative:false,word_pop:true,color:'#ffffff',highlight:'#ffdc55'},
        minimalist_lyric:{font:'Roboto',size:4.25,outline:1,position:85,background:false,karaoke:true,cumulative:true,word_pop:false,color:'#e9ecef',highlight:'#bba6ff'},
        clean:{font:'Arial',size:5,outline:2,background:false,karaoke:false,cumulative:false,word_pop:false,color:'#ffffff'},
        bold:{font:'Impact',size:6,outline:3,background:false,karaoke:false,cumulative:false,word_pop:false,color:'#ffffff'},
        lyrics:{font:'Georgia',size:4.5,outline:1,background:false,karaoke:false,cumulative:false,word_pop:false,color:'#ffffff'},
        karaoke:{font:'Verdana',size:5,outline:2,karaoke:true,cumulative:false,word_pop:false,highlight:'#ffdc55'}
    };
    document.querySelectorAll('[data-preset]').forEach(b=>{
        const sample=b.querySelector?.('.presetSample'),look=presets[b.dataset.preset];
        if(!sample||!look) return;
        const text=document.createElement('span');text.textContent='Aa';
        const line=(look.outline||0)*.7;
        Object.assign(text.style,{fontFamily:`"${look.font}",sans-serif`,fontWeight:['Montserrat','Verdana'].includes(look.font)?'800':'500',fontSize:(12+look.size*2)+'px',
            color:look.color||'#ffffff',webkitTextStroke:`${line}px ${look.outline_color||'#000000'}`,paintOrder:'stroke fill',padding:'0 8px',borderRadius:'5px',lineHeight:'1.5'});
        if(look.word_box) Object.assign(text.style,{background:look.highlight});
        else if(look.background) Object.assign(text.style,{background:'rgba(10,12,20,.78)'});
        if(look.glow) text.style.textShadow=`0 0 ${look.glow+4}px ${look.highlight}`;
        if(look.karaoke&&!look.word_box) {const a=document.createElement('span');a.textContent='a';a.style.color=look.highlight;text.textContent='A';text.append(a);}
        sample.replaceChildren(text);
    });
    document.querySelectorAll('[data-preset]').forEach(b=>b.onclick=()=>{
        const chosen=presets[b.dataset.preset];if(!chosen)return;
        edit(()=>Object.assign(project.style,presetReset,chosen));
        document.querySelectorAll('[data-preset]').forEach(btn=>btn.classList.toggle('active',btn===b));
        if(chosen.animation&&chosen.animation!=='none')triggerAnimationPreview(chosen.animation);
        refresh();
    });
    $('saveStyle').onclick=act(()=>{if(project){localStorage.setItem('captionStyle',JSON.stringify({...project.style,...($('styleScope').value==='selected'?current()?.style_override||{}:{})}));say('Style saved in this browser.');}});
    $('loadStyle').onclick=act(()=>{const s=JSON.parse(localStorage.getItem('captionStyle')||'null');if(!s)throw Error('Save a style first.');edit(()=>{if($('styleScope').value==='selected'&&current()){const {track_mode,translation_language,hide_duplicate_translation,layout_enabled,...rest}=s;const allowed=['font','size','color','highlight','outline','outline_color','shadow','shadow_color','position','background','background_color','background_opacity','word_box','alignment','horizontal','box_width','line_spacing','letter_spacing','box_padding','box_radius','translation_size','translation_color','translation_gap','animation','glow'];current().style_override=Object.fromEntries(Object.entries(rest).filter(([k])=>allowed.includes(k)));}else project.style=s;});refresh();});
    function injectFontFace(family, url) {
        let tag = $('dynamicCustomFonts');
        if (!tag) {
            tag = document.createElement('style');
            tag.id = 'dynamicCustomFonts';
            document.head.appendChild(tag);
        }
        const rule = `@font-face { font-family: ${JSON.stringify(family)}; src: url(${JSON.stringify(url)}); font-display: swap; }`;
        if (!tag.textContent.includes(`"${family}"`)) {
            tag.textContent += '\n' + rule;
        }
    }
    async function loadCustomFonts() {
        try {
            const res = await api('/api/captions/fonts');
            if (res.custom && Array.isArray(res.custom)) {
                res.custom.forEach(f => {
                    injectFontFace(f.family, f.url);
                    if (!Array.from($('font').options).some(o => o.value === f.family)) {
                        $('font').add(new Option(`${f.family} (Custom)`, f.family));
                    }
                });
            }
        } catch {}
    }
    if ($('fontUploadInput')) {
        $('fontUploadInput').onchange = act(async () => {
            const file = $('fontUploadInput').files[0];
            if (!file) return;
            const fd = new FormData();
            fd.append('font_file', file);
            say('Uploading custom font…');
            const res = await api('/api/captions/fonts/upload', 'POST', fd);
            if (res.family && res.url) {
                injectFontFace(res.family, res.url);
                let opt = Array.from($('font').options).find(o => o.value === res.family);
                if (!opt) {
                    opt = new Option(`${res.family} (Custom)`, res.family);
                    $('font').add(opt);
                }
                $('font').value = res.family;
                if (project?.style) {
                    edit(() => { project.style.font = res.family; }, false);
                    drawCaption();
                }
                say(`Custom font "${res.family}" imported and applied!`);
            }
            $('fontUploadInput').value = '';
        });
    }
    // Typing in one field is one undo step, not one per letter.
    let typing={key:'',at:0};
    function typingCheckpoint(key) {
        const now=clockNow();
        if(typing.key!==key||now-typing.at>1500) checkpoint();
        typing={key,at:now};
    }
    $('text').oninput=()=>{
        const c=current();if(!c||busy)return;
        typingCheckpoint(`text:${c.id}`);
        const value=$('text').value;
        if(CaptionTiming.normalizeWs(c.text)!==CaptionTiming.normalizeWs(value)){c.words=[];for(const tr of Object.values(c.translations||{}))tr.status='stale';}
        c.text=value;
        changed(false);
        growEditor();drawTimeline();drawTranslationReview(c);$('words').replaceChildren();$('wordLane').replaceChildren();
    };
    $('text').onchange=()=>{
        const c=current();if(!c)return;
        if(!c.text.trim()){say('A caption needs text. Use Delete to remove the line.',true);return;}
        drawTimeline();drawList();
    };
    // Enter moves to the same field of the next line, so a whole song can be typed without the mouse.
    for(const id of ['text','romanText','sideTranslationText']) $(id).onkeydown=e=>{
        if(e.key!=='Enter'||e.shiftKey||e.isComposing)return;
        e.preventDefault();
        if(selected<project.cues.length-1){select(selected+1);focusEnd(id);}
    };
    /** Editor wrapper around CaptionTiming.setCueTranslation: one undo step, autosave, redraw. */
    async function writeTranslation(cue,lang,text,options={}) {
        if(!project||busy||!cue)return null;
        checkpoint();
        const record=await CaptionTiming.setCueTranslation(cue,lang,text,options);
        changed(false);
        drawList();fillSelection();
        return record;
    }
    if($('sideTranslationText')){
        // Writes are chained so a slower hash can never overwrite newer keystrokes.
        let sideWrite=Promise.resolve();
        $('sideTranslationText').oninput=()=>{
            const c=current();
            if(!c||busy)return;
            const lang=project?.style?.translation_language||'en';
            const val=$('sideTranslationText').value;
            typingCheckpoint(`tr:${c.id}:${lang}`);growEditor();
            sideWrite=sideWrite.then(async()=>{
                if(!project.cues.includes(c))return;
                await CaptionTiming.setCueTranslation(c,lang,val,{status:'approved',locked:Boolean(val.trim()),note:''});
                changed(false);
                drawTimeline();if(current()===c)drawTranslationReview(c);
            }).catch(e=>say(e.message,true));
        };
        $('sideTranslationText').onchange=()=>{drawTimeline();drawList();drawCaption();};
    }
    $('romanText').oninput=()=>{
        const c=current();if(!c||busy)return;
        typingCheckpoint(`roman:${c.id}`);growEditor();
        const value=$('romanText').value.trim(),line=c.text.trim();
        // Emptying the field, or typing what the rules say, goes back to the automatic spelling.
        if(value&&value!==romanLines.get(line))c.romanized={text:value,source:line};else delete c.romanized;
        changed(false);
    };
    $('romanText').onchange=()=>{const c=current();if(c&&!$('romanText').value.trim())$('romanText').value=romanLine(c);drawList();drawCaption();};
    if($('keepTranslation')) $('keepTranslation').onclick=act(async()=>{
        const c=current(),lang=project?.style?.translation_language||'en',entry=c?.translations?.[lang];
        if(!entry?.text)throw Error('This line has no translation to keep.');
        await writeTranslation(c,lang,entry.text,{status:'approved',note:''});
        say('Translation kept.');
    });
    $('anotherVersion').onclick=act(async()=>{
        const c=current(),lang=project.style.translation_language||'en',before=c?.translations?.[lang]?.text;
        if(!before||versionLoading)return;
        const key=versionKey(c,lang),id=project.id;
        versionLoading=key;drawVersion(c);
        say('Loading the other translation model. The first one is unloaded before that, so this can take a minute.');
        try {
            await save();
            const result=await api(`/api/captions/${id}/another-version`,'POST',{cue_id:c.id,language:lang,current:before});
            if(project?.id!==id)return;
            if(result.text){versions.set(key,{text:result.text,from:`${result.model} says`});say('');}
            else say('Both translation models say the same for this line.');
        } finally {versionLoading=null;drawVersion(current());}
    });
    $('useVersion').onclick=act(async()=>{
        const c=current(),lang=project.style.translation_language||'en',key=versionKey(c,lang),found=versions.get(key);
        if(!found||busy)return;
        // A repeated line, such as a chorus, that had the same translation changes with it. Locked lines survive Translate.
        const old=c.translations[lang].text,same=project.cues.filter(x=>x.text===c.text&&x.translations?.[lang]?.text===old);
        checkpoint();
        for(const line of same)await CaptionTiming.setCueTranslation(line,lang,found.text,{status:'approved',locked:true,note:''});
        for(const line of same)versions.set(versionKey(line,lang),{text:old,from:'What it was before'});
        changed(false);drawTimeline();drawList();fillSelection();
        say(`Changed. Translating again won’t replace it.${same.length>1?` ${same.length} lines with the same words changed.`:''}`);
    });
    $('closeVersion').onclick=()=>{const c=current();if(c){versions.delete(versionKey(c,project.style.translation_language||'en'));drawVersion(c);}};
    if($('retranslateLine')) $('retranslateLine').onclick=act(async()=>{
        await translateLine();
    });
    if($('showDuplicateTranslation')) $('showDuplicateTranslation').onchange=()=>{
        const c=current();if(!c)return;
        const show=$('showDuplicateTranslation').checked;
        edit(()=>{if(show)c.show_duplicate_translation=true;else delete c.show_duplicate_translation;},false);
        drawCaption();
    };
    for(const k of ['start','end']) $(k).onchange=()=>{if(current())timingEdit(()=>{current()[k]=Number($(k).value);current().words=[];});};
    $('setStart').onclick=()=>{if(current())timingEdit(()=>{current().start=video.currentTime;current().words=[];});};
    $('setEnd').onclick=()=>{if(current())timingEdit(()=>{current().end=video.currentTime;current().words=[];});};
    $('add').onclick=act(()=>{
        if(!project)return;const t=video.currentTime;
        if(project.cues.some(c=>c.start<=t&&c.end>t))throw Error('There is already a caption here. Move the red line to an empty spot first.');
        const next=project.cues.find(c=>c.start>t),end=Math.min(t+2,next?.start??project.duration);
        if(end-t<.05)throw Error('There is no room for a caption here.');
        $('getCaptions').hidden=true;switchDock('style');
        edit(()=>{const cue={start:t,end,text:'New caption',words:[]};project.cues.push(cue);project.cues.sort((a,b)=>a.start-b.start);selected=project.cues.indexOf(cue);});
    });
    $('delete').onclick=()=>{if(current())edit(()=>{project.cues.splice(selected,1);selected=Math.min(selected,project.cues.length-1);});};
    $('split').onclick=act(()=>{
        const c=current(),t=video.currentTime;if(!c||t<=c.start||t>=c.end)throw Error('Place the playhead inside the selected line.');
        edit(()=>project.cues.splice(selected,1,...CaptionTiming.splitCaption(c,t,'cue_'+Date.now().toString(36)+'_'+Math.random().toString(36).slice(2))));
    });
    $('merge').onclick=()=>{const c=current(),next=project?.cues[selected+1];if(c&&next)edit(()=>project.cues.splice(selected,2,CaptionTiming.mergeCaptions(c,next)));};
    $('estimateWords').onclick=()=>{const c=current();if(c)timingEdit(()=>{const words=c.text.trim().split(/\s+/);c.words=words.map((text,i)=>({text,start:i===0?c.start:c.start+(c.end-c.start)*i/words.length,end:i===words.length-1?c.end:c.start+(c.end-c.start)*(i+1)/words.length}));c.karaoke={state:'estimated',note:'Evenly spaced estimates, not audio alignment'};say('Word timings are evenly spaced estimates for this line only. Play this line to see highlighting; adjust the timings while listening.');});};
    $('shiftAll').onclick=act(()=>{
        if(!project)return;const shift=Number($('shift').value);
        if(!Number.isFinite(shift)||project.cues.some(c=>c.start+shift<0||c.end+shift>project.duration))throw Error('That shift would move captions outside the video.');
        edit(()=>project.cues.forEach(c=>{c.start+=shift;c.end+=shift;c.words.forEach(w=>{w.start+=shift;w.end+=shift;});}));
    });
    if($('cueSearch')) $('cueSearch').oninput=()=>drawList();
    $('openTranslatorBtn').onclick=()=>{
        $('translationPanel').showModal?.();
        if(!translationModelsLoaded) refreshTranslationModels();
    };
    if($('toggleFindReplace')) $('toggleFindReplace').onclick=()=>{
        const bar=$('findReplaceBar');
        if(bar){bar.hidden=!bar.hidden;if(!bar.hidden)$('cueFindInput')?.focus?.();}
    };
    if($('cueReplaceAllBtn')) $('cueReplaceAllBtn').onclick=act(()=>{
        if(!project?.cues?.length)throw Error('Add or transcribe captions first.');
        const findVal=String($('cueFindInput')?.value||'');
        if(!findVal)throw Error('Enter text to find.');
        const repVal=String($('cueReplaceInput')?.value??'');
        let hits=0;
        const updated=copy(project.cues);
        updated.forEach(c=>{
            if(!c.text.includes(findVal))return;
            const nextText=c.text.split(findVal).join(repVal).replace(/\s+/g,' ').trim();
            if(!nextText||nextText===c.text)return;
            hits++;
            c.text=nextText;
            if(Array.isArray(c.words)&&c.words.length)c.words=[];
        });
        if(hits){
            CaptionTiming.validate(updated,project.duration);
            edit(()=>{project.cues=updated;});
        }
        say(hits?`Replaced across ${hits} caption line(s).`:'No matching caption text found.');
    });
    for(const [id,maxWords] of [['chunk1w',2],['chunk3w',3],['chunk5w',5]]){
        const btn=$(id);
        if(btn) btn.onclick=act(()=>{
            if(!project?.cues?.length)throw Error('Add or transcribe captions first.');
            let seq=0;
            const next=CaptionTiming.chunkCues(project.cues,maxWords,()=>'cue_'+Date.now().toString(36)+'_'+Math.random().toString(36).slice(2,6)+'_'+(++seq));
            CaptionTiming.validate(next,project.duration);
            edit(()=>{
                project.cues=next;
                selected=project.cues.length?Math.min(Math.max(0,selected),project.cues.length-1):-1;
            });
            say(`You now have ${project.cues.length} lines.`);
        });
    }
    if($('closeGapsBtn')) $('closeGapsBtn').onclick=act(()=>{
        if(!project?.cues?.length)throw Error('Add or transcribe captions first.');
        const next=CaptionTiming.closeGapsAndFixOverlaps(project.cues,project.duration,0.35);
        CaptionTiming.validate(next,project.duration);
        edit(()=>{project.cues=next;});
        say('Small gaps closed.');
    });
    for(const [id,mode] of [['caseUpperBtn','upper'],['caseTitleBtn','title'],['caseLowerBtn','lower'],['stripPunctBtn','strip_punct']]){
        const btn=$(id);
        if(btn) btn.onclick=act(()=>{
            if(!project?.cues?.length)throw Error('Add or transcribe captions first.');
            const next=CaptionTiming.transformCuesText(project.cues,mode);
            CaptionTiming.validate(next,project.duration);
            edit(()=>{project.cues=next;});
        });
    }
    function undo(redo=false) {
        if(!project||busy)return;const source=redo?future:history,dest=redo?history:future;if(!source.length)return;
        const state=source.pop();
        if(state._composition){dest.push({_composition:compositionSettings()});fillComposition(state._composition);storeDraft('composition',{source:project.source,settings:state._composition});drawCaption();return;}
        if(state._sequence){dest.push({_sequence:clipSequence.map(c=>({...c}))});clipSequence=state._sequence;drawSequenceLists();return;}
        dest.push(snapshot());Object.assign(project,state);selected=Math.min(selected,project.cues.length-1);changed();refresh();
    }
    $('undo').onclick=()=>undo();$('redo').onclick=()=>undo(true);
    function saveLyricsDraft() {
        if(project) storeDraft('lyrics', {text:$('lyrics').value, language:$('alignLanguage').value, start:$('alignStart').value, end:$('alignEnd').value});
    }
    $('lyrics').oninput=saveLyricsDraft;
    $('alignLanguage').onchange=saveLyricsDraft;
    $('alignStart').onchange=saveLyricsDraft;
    $('alignEnd').onchange=saveLyricsDraft;
    $('clearLyricsDraft').onclick=()=>{if(project)storeDraft('lyrics',null);$('lyrics').value='';};
    $('paste').onclick=()=>{
        if(!project)return;
        $('alignStart').value=0;
        $('alignEnd').value=project.duration.toFixed(3);
        $('alignLanguage').value=$('language').value||'auto';
        const draft=readDraft('lyrics');
        if(draft&&draft.text) {
            $('lyrics').value=draft.text;
            if(draft.language)$('alignLanguage').value=draft.language;
            if(draft.start!==undefined)$('alignStart').value=draft.start;
            if(draft.end!==undefined)$('alignEnd').value=draft.end;
        }
        // With captions already timed, keeping that timing is the usual choice. Otherwise the app has to listen.
        const timed=project.cues.length>0;
        $('correctLyrics').classList.toggle('primary',timed);$('alignLyrics').classList.toggle('primary',!timed);
        $('alignLyrics').textContent=timed?'Listen again and match':'Match to the singing';
        $('lyricsHint').hidden=!timed;
        $('lyricsDialog').showModal();
    };
    $('fixWithLyrics').onclick=$('lyricsMenu').onclick=()=>$('paste').onclick();
    $('useCurrentLyrics').onclick=()=>{
        $('lyrics').value=project.cues.map(c=>c.text).join('\n');
        saveLyricsDraft();
    };
    $('correctLyrics').onclick=act(async()=>{
        if(!$('lyrics').value.trim())throw Error('Paste your correct lyrics first.');
        if(!project.cues?.length)throw Error('Transcribe the audio or import subtitles first so we have line timings to match.');
        const options={text:$('lyrics').value,language:$('alignLanguage').value,start:Number($('alignStart').value),end:Number($('alignEnd').value)};
        $('correctLyrics').disabled=true;
        try {checkpoint();await job('correct-lyrics',options);$('lyricsDialog').close();}
        finally {$('correctLyrics').disabled=false;}
    });
    $('alignLyrics').onclick=act(async()=>{
        if(!$('lyrics').value.trim())throw Error('Paste the lyrics sung in this video first.');
        const options={text:$('lyrics').value,language:$('alignLanguage').value,start:Number($('alignStart').value),end:Number($('alignEnd').value),review:true};
        $('alignLyrics').disabled=true;
        try {checkpoint();await job('align',{...options,sections:true});$('lyricsDialog').close();} finally {$('alignLyrics').disabled=false;}
    });
    $('resumeLyrics').onclick=act(async()=>{
        if(!$('lyrics').value.trim())throw Error('Restore the same pasted lyrics, language and range before resuming.');
        await job('align',{text:$('lyrics').value,language:$('alignLanguage').value,
            start:Number($('alignStart').value),end:Number($('alignEnd').value),review:true,sections:true,resume:true});
        $('lyricsDialog').close();
    });
    let lyricListenEnd=null;
    video.addEventListener('timeupdate',()=>{
        if(lyricListenEnd!==null && video.currentTime>=lyricListenEnd){video.pause();lyricListenEnd=null;}
    });
    $('lyricReviewDialog').addEventListener('close',()=>{video.pause();lyricListenEnd=null;});
    function showLyricReview() {
        const proposal=project?.lyric_proposal;
        if(!proposal)return;
        const rows=$('lyricReviewRows');rows.replaceChildren();
        const cues=proposal.cues.filter(c=>c.start>=proposal.start && c.end<=proposal.end);
        const flagged=cues.filter(needsReview).length;
        $('lyricReviewSummary').textContent=`${cues.length} proposed lines · ${flagged} need timing review. Your saved captions are unchanged. Listen to the song and compare the text below. Timing labels are checks, not accuracy scores.`;
        for(const cue of cues) {
            const card=document.createElement('article');card.className='lyricReviewRow';
            const timing=document.createElement('button');timing.type='button';
            timing.textContent=`Listen ${cue.start.toFixed(2)}–${cue.end.toFixed(2)} s`;
            timing.onclick=act(async()=>{$('loop').checked=false;lyricListenEnd=cue.end;video.currentTime=cue.start;await startVideo();});
            const label=document.createElement('strong');label.textContent=needsReview(cue)?'Check timing':'Word timings available';
            const old=document.createElement('p');
            old.textContent='Current: '+(project.cues.filter(c=>c.start<cue.end && c.end>cue.start).map(c=>c.text).join(' / ')||'(No caption here)');
            const next=document.createElement('p');next.textContent='Proposed: '+cue.text;
            const note=document.createElement('small');note.textContent=cue.karaoke?.note||'Review while listening, especially sustained notes and repeated choruses.';
            card.append(timing,label,old,next,note);rows.append(card);
        }
        $('lyricReviewDialog').showModal();
    }
    $('reviewLyrics').onclick=showLyricReview;
    $('closeLyricReview').onclick=()=>{video.pause();$('lyricReviewDialog').close();};
    async function finishLyricReview(action) {
        video.pause();await save();
        const proposal=project.lyric_proposal;if(!proposal)return;
        if(action==='apply')checkpoint();
        project=await api(`/api/captions/${project.id}/lyric-proposal`,'POST',
            {revision:project.revision,id:proposal.id,action});
        $('lyricReviewDialog').close();selected=0;refresh();
    }
    $('applyLyricReview').onclick=act(()=>finishLyricReview('apply'));
    $('discardLyricReview').onclick=act(()=>finishLyricReview('discard'));
    for(const id of ['translationNotes','translationGlossary','translationModel'])$(id).onchange=()=>{
        if(project)edit(()=>{project.translation_settings={notes:$('translationNotes').value,glossary:$('translationGlossary').value,model:$('translationModel').value};},false);secondAsked='';
    };
    const ROLE_LABELS={helper:'Helper',translator:'Translator'};
    async function refreshTranslationModels(){
        if(translationModelsPending) return translationModelsPending;
        translationModelsPending=(async()=>{
            try{
                const data=await api('/api/captions/translation-models');
                translationModelsLoaded=true;
                const currentVal=$('translationModel').value||(project?.translation_settings?.model||'');
                const auto=data.auto||{};
                translationSetup=data.setup||null;
                const autoLabel=auto.available?`Best for this PC: ${auto.model}`:'No translator installed yet';
                const label=m=>`${m.name}, ${(m.roles||[]).map(r=>ROLE_LABELS[r]||r).join(' / ')}`;
                $('translationModel').replaceChildren(new Option(autoLabel,''),...(data.models||[]).map(m=>new Option(label(m),m.name)));
                if(currentVal&&(data.models||[]).some(m=>m.name===currentVal))$('translationModel').value=currentVal;
                const size=translationSetup?.size_bytes?` (${(translationSetup.size_bytes/1e9).toFixed(1)} GB)`:'';
                $('setupTranslationModel').textContent=translationSetup?`Set up ${translationSetup.name}${size}`:'Set up a translator';
                $('setupTranslationModel').hidden=Boolean(auto.available&&!translationSetup);
            }catch(e){say(e.message,true);}
            finally{translationModelsPending=null;}
        })();
        return translationModelsPending;
    }
    if($('findTranslationModels')) $('findTranslationModels').onclick=act(async()=>{await refreshTranslationModels();say('');});
    if($('setupTranslationModel')) $('setupTranslationModel').onclick=()=>{
        if(typeof window.openAISetup==='function')window.openAISetup(translationSetup?.item_id);
    };
    const translateJob=(ids=null,resume=false)=>job('translate',{language:project.style.translation_language||'en',ids,resume});
    /** Translating one line on request replaces it even if it was typed by hand. */
    async function translateLine() {
        const c=current();if(!c)throw Error('Click a line first.');
        const entry=c.translations?.[project.style.translation_language||'en'];
        if(entry?.locked) edit(()=>{entry.locked=false;},false);
        await translateJob([c.id]);
    }
    $('translateAll').onclick=act(async()=>{
        if(!project?.cues.length)throw Error('Add captions first, then translate them.');
        await translateJob();
    });
    $('translateSelected').onclick=act(translateLine);
    $('resumeTranslation').onclick=act(async()=>{$('translationPanel').close();await translateJob(null,true);});
    $('closeTranslationPanel').onclick=()=>$('translationPanel').close();
    /** Put a finished translation under its lines. Lines the translator was unsure about stay marked until kept. */
    async function applyTranslations() {
        const proposal=project?.translation_proposal;if(!proposal)return;
        const lines=copy(proposal.lines);
        // Translations someone typed or kept by hand are locked, and the server leaves those alone.
        const open=Object.keys(lines).filter(id=>!project.cues.find(c=>c.id===id)?.translations?.[proposal.language]?.locked);
        let unsure=0;
        for(const id of open) if(lines[id].note&&lines[id].route!=='same'){lines[id].status='review';unsure++;}
        checkpoint();
        try {
            project=await api(`/api/captions/${project.id}/translation-proposal`,'POST',{id:proposal.id,revision:project.revision,action:'apply',lines});
        } catch(e) {
            if(e.status!==409)throw e;
            history.pop();
            project=await api(`/api/captions/${project.id}/translation-proposal`,'POST',{id:proposal.id,revision:project.revision,action:'discard'});
            refresh();say('Your captions changed while they were being translated. Press Translate again.',true);return;
        }
        if(project.style.track_mode==='original'){project.style.track_mode='both';dirty=true;generation++;await save();}
        refresh();
        const same=open.filter(id=>lines[id].route==='same').length,total=open.length-same,kept=Object.keys(lines).length-open.length;
        say(`${total} line${total===1?'':'s'} translated.${same?` ${same} already in ${languageName(proposal.language)}.`:''}${unsure?` ${unsure} marked to check.`:''}${kept?` Kept ${kept} you wrote yourself.`:''}`);
    }
    document.querySelectorAll('[data-track]').forEach(b=>{b.onclick=()=>{$('track_mode').value=b.dataset.track;$('track_mode').onchange();};});
    async function downloadCaptionFile(path, filename) {
        await save();
        const response = await fetch(`/api/captions/${project.id}/${path}`);
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            throw Error(error.error || 'Could not export captions. Please try again.');
        }
        const url = URL.createObjectURL(await response.blob());
        const link = document.createElement('a');
        link.href = url; link.download = filename;
        document.body.append(link); link.click(); link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 60000);
    }
    /* Export guard: nothing is silently dropped from a bilingual or translation export. */
    let exportGuardResolve=null;
    function closeExportGuard(choice){
        const resolve=exportGuardResolve;exportGuardResolve=null;
        if($('exportGuardDialog')?.open)$('exportGuardDialog').close();
        resolve?.(choice);
    }
    async function exportGuard(mode) {
        if(!project||mode==='original')return {proceed:true,skip:false};
        await save();
        const language=project.style.translation_language||'en';
        const report=await api(`/api/captions/${project.id}/translation-status?language=${encodeURIComponent(language)}`);
        const pending=[...report.review,...report.stale],missing=report.missing;
        if(!pending.length&&!missing.length)return {proceed:true,skip:false};
        const total=pending.length+missing.length;
        $('exportGuardTitle').textContent=pending.length?`${total} line${total===1?'':'s'} to check first`:`${total} line${total===1?' has':'s have'} no translation`;
        $('exportGuardKeep').hidden=!pending.length;$('exportGuardSkip').textContent=pending.length?'Export without them':'Export anyway';
        $('exportGuardSkip').classList.toggle('primary',!pending.length);$('exportGuardReview').textContent=pending.length?'Check them':'Add it now';
        const parts=[];
        if(pending.length)parts.push(`${pending.length} translation${pending.length===1?'':'s'} may not match the line.`);
        if(missing.length&&pending.length)parts.push(`${missing.length} line${missing.length===1?' has':'s have'} no translation yet.`);
        parts.push(mode==='translation'?'These lines will be left out of the export.':'These lines will show only the original text.');
        $('exportGuardSummary').textContent=parts.join(' ');
        const rows=$('exportGuardRows');rows.replaceChildren();
        for(const item of [...pending,...missing].sort((a,b)=>a.index-b.index).slice(0,8)){
            const li=document.createElement('li');
            const badge=document.createElement('span');badge.className='trBadge '+(item.status||'missing');
            badge.textContent=item.status==='missing'?'No translation':item.status==='stale'?'Line changed':'Check';
            const label=document.createElement('span');label.textContent=`#${item.index+1} ${item.text}${item.translation?' → '+item.translation:''}`;
            li.append(badge,label);rows.append(li);
        }
        if(total>8){const more=document.createElement('li');more.className='hint';more.textContent=`…and ${total-8} more.`;rows.append(more);}
        $('exportGuardKeep').disabled=!pending.length;
        const choice=await new Promise(resolve=>{exportGuardResolve=resolve;$('exportGuardDialog').showModal();});
        if(choice==='keep'){
            checkpoint();
            for(const item of pending){
                const cue=project.cues.find(c=>c.id===item.id),entry=cue?.translations?.[language];
                if(entry?.text)await CaptionTiming.setCueTranslation(cue,language,entry.text,{status:'approved',note:''});
            }
            changed();await save();
            say(`${pending.length} translation${pending.length===1?'':'s'} kept and approved.`);
            return {proceed:true,skip:missing.length>0};
        }
        if(choice==='review'){
            const first=[...pending,...missing].sort((a,b)=>a.index-b.index)[0];
            const index=project.cues.findIndex(c=>c.id===first?.id);
            if(index>=0){select(index);$('sideTranslationText')?.focus?.();}
            return {proceed:false};
        }
        return choice==='skip'?{proceed:true,skip:true}:{proceed:false};
    }
    if($('exportGuardKeep')){
        $('exportGuardKeep').onclick=()=>closeExportGuard('keep');
        $('exportGuardReview').onclick=()=>closeExportGuard('review');
        $('exportGuardSkip').onclick=()=>closeExportGuard('skip');
        $('exportGuardCancel').onclick=()=>closeExportGuard('cancel');
        $('exportGuardDialog').addEventListener('close',()=>closeExportGuard('cancel'));
    }
    async function guardedCaptionFile(mode,path,filename){
        const guard=await exportGuard(mode);
        if(!guard.proceed)return;
        const separator=path.includes('?')?'&':'?';
        await downloadCaptionFile(guard.skip?`${path}${separator}skip_missing=1`:path,filename);
    }
    $('translationSrt').onclick=act(()=>guardedCaptionFile('translation',`srt?mode=translation&language=${project.style.translation_language||'en'}`, 'translation.srt'));
    $('bilingualSrt').onclick=act(()=>guardedCaptionFile('both',`srt?mode=both&language=${project.style.translation_language||'en'}`, 'bilingual.srt'));
    $('styledAss').onclick=act(()=>guardedCaptionFile(project.style.track_mode||'original','ass', 'captions.ass'));
    $('cancelLyrics').onclick=()=>$('lyricsDialog').close();
    $('applyLyrics').onclick=act(()=>{
        const lines=$('lyrics').value.split(/\r?\n/).map(l=>l.trim()).filter(Boolean);
        if(!lines.length||lines.length>5000)throw Error('Paste between 1 and 5,000 lines.');
        if(project.cues.length&&!confirm('Replace existing captions with these lyrics? You can undo this.'))return;
        edit(()=>{project.cues=lines.map((text,i)=>({text,start:project.duration*i/lines.length,end:project.duration*(i+1)/lines.length,words:[]}));project.timing='estimated';selected=0;});
        $('lyricsDialog').close();$('getCaptions').hidden=true;$('timingNote').textContent='Evenly spaced lyric estimates — drag each line to match the vocals. These have not been aligned to the audio.';
    });
    $('subtitleFile').onchange=act(async()=>{
        const file=$('subtitleFile').files[0];if(!file||!project)return;
        if(file.size>2000000)throw Error('Use a subtitle file smaller than 2 MB.');
        const data=await api(`/api/captions/${project.id}/import`,'POST',{text:await file.text()});
        if(project.cues.length&&!confirm('Replace existing captions with this file? You can undo this.'))return;
        edit(()=>{project.cues=data.cues;project.timing='imported';selected=0;});$('getCaptions').hidden=true;$('subtitleFile').value='';
    });
    async function job(kind,options) {
        if(!project)return;await save();
        project=await api(`/api/captions/${project.id}/${kind}`,'POST',{...options,revision:project.revision});
        pendingPreview=kind==='render' && options.preview;pendingExport=kind==='render' && !options.preview;
        setBusy(true);say(project.status);poll();
    }
    function needsReview(c){return !c.words?.length || ['review','estimated','edited'].includes(c.karaoke?.state);}
    function drawKaraokeSummary() {
        if(!project)return;
        const total=project.cues.length, missing=project.cues.filter(c=>!c.words?.length).length;
        const wants=Boolean(project.style.karaoke||project.style.cumulative||project.style.word_pop||project.style.word_box);
        $('karaokeHelp').hidden=!(wants&&missing&&total);
        $('karaokeSummary').textContent=missing===total?'The app needs to find when each word is sung.':`${missing} line${missing===1?' has':'s have'} no word timing yet.`;
        $('restoreKaraoke').disabled=busy||!project.karaoke_backup;
    }
    async function addKaraoke(index, extra={}) {
        if(!project?.cues.length)throw Error('Import subtitles or add lines first.');
        video.pause();checkpoint();await job('karaoke',{language:$('karaokeLanguage').value,index,...extra});
    }
    $('estimateMissing').onclick=act(()=>{if(!project||!confirm('Use evenly spaced estimates for all lines still missing word timings? These are not matched to the audio.'))return;timingEdit(()=>project.cues.filter(c=>!c.words?.length).forEach(c=>{const words=c.text.trim().split(/\s+/);c.words=words.map((text,i)=>({text,start:i===0?c.start:c.start+(c.end-c.start)*i/words.length,end:i===words.length-1?c.end:c.start+(c.end-c.start)*(i+1)/words.length}));c.karaoke={state:'estimated',note:'Evenly spaced estimates, not audio alignment'};}));});
    $('karaokeAll').onclick=act(()=>addKaraoke());
    $('karaokeReview').onclick=act(()=>addKaraoke(undefined,{only_review:true}));
    $('karaokeResume').onclick=act(()=>addKaraoke(undefined,{resume:true}));
    $('karaokeLine').onclick=act(()=>{if(current())return addKaraoke(selected);});
    $('nextReview').onclick=()=>{if(!project)return;for(let n=1;n<=project.cues.length;n++){const i=(Math.max(-1,selected)+n)%project.cues.length;if(needsReview(project.cues[i])){select(i);return;}}say('No lines are flagged. You can still review any line while listening.');};
    $('markReviewed').onclick=act(()=>{if(!current()?.words?.length)throw Error('Add word timings before marking this line reviewed.');edit(()=>{current().karaoke={...current().karaoke,state:'checked',note:'Reviewed manually'};});});
    $('restoreKaraoke').onclick=act(async()=>{if(!project||!confirm('Restore captions from before the last karaoke operation? Current caption edits will be replaced; your video and style are kept.'))return;await save();checkpoint();project=await api(`/api/captions/${project.id}/restore-karaoke`,'POST',{revision:project.revision});selected=0;refresh();});
    $('transcribe').onclick=act(async()=>{
        if(project?.cues.length&&!confirm('Replace existing captions with automatic transcription? The current version stays saved if transcription fails.'))return;
        checkpoint();await job('transcribe',{language:$('language').value});
    });
    // A 5-second check is not an export: it renders approved translations only and never blocks on review.
    $('renderCheck').onclick=act(()=>{if(compositionPending())throw Error('Press "Update video" first, so your changes are in the video.');$('exportDialog').close();return job('render',{preview:true,quality:$('renderQuality').value||'standard',force_cpu:$('renderCpu').checked,skip_unapproved:true,start:Math.min(video.currentTime,Math.max(0,project.duration-.1))});});
    $('export').onclick=act(async()=>{
        if(compositionPending())throw Error('Press "Update video" first, so your changes are in the video.');
        $('exportDialog').close?.();
        const guard=await exportGuard(project.style.track_mode||'original');if(!guard.proceed)return;
        return job('render',{preview:false,quality:$('renderQuality').value||'standard',force_cpu:$('renderCpu').checked,skip_unapproved:guard.skip});
    });
    $('srt').onclick=act(async()=>{await save();const a=document.createElement('a');a.href=`/api/captions/${project.id}/srt`;a.click();});
    $('stop').onclick=act(async()=>{
        if(!project)return;
        if(project.state!=='busy'){say('Nothing is running for this project.');return;}
        if(!confirm('Stop the current task for this project? Saved captions are kept; other app jobs keep running.'))return;
        const d=await api(`/api/captions/${project.id}/cancel`,'POST',{});
        say(d.status||'Stopping…');
        if(d.cancelled)poll();
    });
    $('closeRender').onclick=()=>{$('renderVideo').pause();$('renderDialog').close();};
    window.addEventListener('resize',()=>{fitVideo();drawTimeline();});
    if(typeof ResizeObserver !== 'undefined') {
        const centerEl = document.querySelector('.stageWrap');
        if(centerEl) {
            new ResizeObserver(()=>{fitVideo();drawTimeline();}).observe(centerEl);
        }
    }
    window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
    document.addEventListener('keydown',e=>{
        if(document.querySelector('dialog[open]')) {
            if(e.key === 'Escape') {
                const openModal = document.querySelector('dialog[open]');
                if(openModal) openModal.close?.();
            }
            return;
        }
        const menu=e.key==='Escape'&&document.querySelector('details.menu[open]');
        if(menu) {e.preventDefault();menu.open=false;menu.querySelector('summary').focus();return;}
        if(/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
        if(!project||document.body.classList.contains('no-project'))return;
        if(e.code==='Space'){if(/BUTTON|SUMMARY/.test(e.target.tagName))e.target.blur();e.preventDefault();$('play').click();}
        if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();undo(e.shiftKey);}
        if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='b'){e.preventDefault();splitClipAtPlayhead();}
        if(e.key==='['&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();$('setStart')?.click?.();}
        if(e.key===']'&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();$('setEnd')?.click?.();}
        if(e.key.toLowerCase()==='s'&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();$('split')?.click?.();}
        if(e.altKey&&(e.key==='ArrowUp'||e.key==='ArrowDown')){
            e.preventDefault();
            if(project?.cues?.length){
                const nextIdx=Math.max(0,Math.min(project.cues.length-1,(selected<0?0:selected)+(e.key==='ArrowUp'?-1:1)));
                select(nextIdx);
            }
        }
        if(e.key.toLowerCase()==='g'&&!e.ctrlKey&&!e.metaKey&&!e.altKey){
            e.preventDefault();
            const modes=['off','tiktok','shorts','frame'];
            const preset=$('safePreset');
            if(preset){
                const idx=modes.indexOf(preset.value);
                preset.value=modes[(idx+1)%modes.length];
                syncSafeGuides('select');
            }
        }
        if(e.key==='ArrowLeft'&&!e.altKey){
            e.preventDefault();
            const step = e.shiftKey ? 1.0 : 0.1;
            video.currentTime = Math.max(0, video.currentTime - step);
            drawTimeline();
        }
        if(e.key==='ArrowRight'&&!e.altKey){
            e.preventDefault();
            const step = e.shiftKey ? 1.0 : 0.1;
            video.currentTime = Math.min(video.duration || 0, video.currentTime + step);
            drawTimeline();
        }
        if((e.key==='Delete' || e.key==='Backspace') && selected !== null && selected !== undefined && project?.cues?.[selected]){
            e.preventDefault();
            deleteSelected();
        }
        if(e.key.toLowerCase()==='l' && !e.ctrlKey && !e.metaKey){
            e.preventDefault();
            const loopEl = $('loop');
            if(loopEl){loopEl.checked = !loopEl.checked; loopEl.dispatchEvent(new Event('change'));}
        }
    });
    function sendCaptionsHeartbeat() {
        fetch('/api/heartbeat', {
            method: 'POST',
            headers: token ? { 'X-Media-Token': token } : {},
            keepalive: true,
        }).catch(()=>{});
    }
    setInterval(sendCaptionsHeartbeat, 4000);
    sendCaptionsHeartbeat();
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') sendCaptionsHeartbeat();
    });
    window.addEventListener('focus', () => sendCaptionsHeartbeat());
    
    if($('shortcutsBtn')) $('shortcutsBtn').onclick = () => {
        const d = $('shortcutsDialog');
        if(d) d.showModal?.();
    };
    if($('closeShortcuts')) $('closeShortcuts').onclick = () => {
        const d = $('shortcutsDialog');
        if(d) d.close?.();
    };
    $('openExport').onclick=()=>{$('exportDone').hidden=true;$('exportDialog').showModal();};
    $('closeExport').onclick=()=>$('exportDialog').close();
    $('showStart').onclick=act(showStart);
    $('openGetCaptions').onclick=()=>{$('getCaptions').hidden=!$('getCaptions').hidden;};
    $('closeGetCaptions').onclick=()=>{$('getCaptions').hidden=true;};
    // Split and Delete act on whatever is selected on the timeline.
    $('splitHere').onclick=()=>{if(activePane==='video')splitClipAtPlayhead();else $('split').click();};
    function deleteSelected() {
        if(!project||busy)return;
        if(activePane==='video') {
            if(clipSequence.length<2){say('This is the only clip. To change it, use Replace the video.',true);return;}
            checkpointSequence();clipSequence.splice(Math.min(selectedClip,clipSequence.length-1),1);selectedClip=0;drawSequenceLists();
        } else if(activePane==='audio') {if(!$('clearMusicBtn').hidden)$('clearMusicBtn').click();}
        else if(activePane==='stickers') $('clearStickerBtn').click();
        else if(activePane==='broll') {$('compClearBroll').checked=true;$('compBroll').value='';$('compBrollLibrary').value='';$('comp_broll_duration').value='0';syncApplyBar();drawTimeline();}
        else if(activePane==='title') {$('comp_title_text').value='';$('comp_title_text').onchange();}
        else if(current()) $('delete').click();
    }
    $('deleteHere').onclick=deleteSelected;
    // Menus close after a choice or a click elsewhere.
    document.addEventListener('click',e=>{
        for(const menu of document.querySelectorAll('details.menu[open]')) {
            const inside=menu.contains(e.target);
            if(!inside||e.target.closest('.menuPanel button')) menu.open=false;
        }
    });
    // Drop a video on the start screen.
    const dropTarget=$('dropTarget');
    dropTarget.ondragover=e=>{e.preventDefault();dropTarget.classList.add('over');};
    dropTarget.ondragleave=()=>dropTarget.classList.remove('over');
    dropTarget.ondrop=act(async e=>{
        e.preventDefault();dropTarget.classList.remove('over');
        const file=e.dataTransfer?.files?.[0];if(!file||busy)return;
        const form=new FormData();form.append('video',file);await create(form);
    });
    /** Long songs open zoomed in enough to read the captions. */
    function fitZoom() {$('zoom').value=String(Math.max(1,Math.min(20,Math.round((project?.duration||0)/30))));}
    $('timelineScroll').onwheel=e=>{
        if(!project)return;
        const scroll=$('timelineScroll');
        if(e.ctrlKey||e.metaKey) {
            e.preventDefault();
            const x=e.clientX-scroll.getBoundingClientRect().left,at=(scroll.scrollLeft+x)/$('timeline').clientWidth;
            $('zoom').value=String(Math.max(1,Math.min(20,Number($('zoom').value)*(e.deltaY<0?1.2:1/1.2))));
            drawTimeline();scroll.scrollLeft=at*$('timeline').clientWidth-x;
        } else if(!e.shiftKey&&Math.abs(e.deltaY)>Math.abs(e.deltaX)) {e.preventDefault();scroll.scrollLeft+=e.deltaY;}
    };

    /** Zooming with the buttons or the slider keeps the red line in view. */
    function setZoom(value) {
        $('zoom').value=String(Math.max(1,Math.min(20,value)));drawTimeline();
        const scroll=$('timelineScroll');
        if(project?.duration) scroll.scrollLeft=video.currentTime/project.duration*$('timeline').clientWidth-scroll.clientWidth/2;
    }
    $('zoom').oninput=()=>setZoom(Number($('zoom').value));
    $('zoomOutBtn').onclick=()=>setZoom(Number($('zoom').value)/1.5);
    $('zoomInBtn').onclick=()=>setZoom(Number($('zoom').value)*1.5);
    $('zoomFitBtn').onclick=()=>setZoom(1);

    $('restoreNarrationBtn').onclick = act(async () => {
        if(!project?.narration_backup || !confirm('Restore the original audio and caption timings from before the AI voiceover?')) return;
        await save();
        video.pause();
        project = await api(`/api/captions/${project.id}/restore-narration`, 'POST', {revision: project.revision});
        history=[];future=[];selected=0;mountVideo();refresh();
    });

    async function checkRestart() {
        try {const health=await api('/api/health_check');$('restartNotice').hidden=!health.needs_restart;} catch {}
    }
    $('restartNow').onclick=act(async()=>{
        await save();
        say('Restarting local app engine…');
        await api('/api/restart','POST',{});
        setTimeout(()=>location.reload(),2500);
    });
    checkRestart();setInterval(checkRestart,30000);

    setBusy(false);tick();
    (async()=>{
        await loadCustomFonts();
        const items = await listProjects().catch(() => []);
        const searchStr = typeof window !== 'undefined' && window.location ? window.location.search : '';
        const urlParams = (typeof URLSearchParams !== 'undefined' && searchStr) ? new URLSearchParams(searchStr) : null;
        const reqPid = urlParams?.get('project');
        const importPath = urlParams?.get('import');
        if(reqPid) {
            try { await load(reqPid); } catch (_) {}
        } else if (importPath) {
            try {
                const norm = importPath.replace(/\\/g, '/').toLowerCase();
                const existing = (Array.isArray(items) ? items : []).find(p => p.origin_path && p.origin_path.replace(/\\/g, '/').toLowerCase() === norm);
                if (existing) {
                    await load(existing.id);
                } else {
                    const f = new FormData();
                    f.append('path', importPath);
                    await create(f);
                }
                if (project?.id && typeof window !== 'undefined' && window.history?.replaceState) {
                    window.history.replaceState({}, '', `/captions?project=${encodeURIComponent(project.id)}`);
                }
            } catch (err) {
                say(err.message || 'Could not open that video in Captions Studio.', true);
            }
        }
        await refreshLibraries();
    })().catch(e=>say(e.message,true));

})();

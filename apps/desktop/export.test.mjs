import {test} from "node:test";
import assert from "node:assert/strict";
import {makeDocument} from "./src/export.ts";
const sample="# Heading\n\nA **bold** idea.\n\n- Example";
for (const type of ["pdf","docx","txt","md"]) {
  test(type,async()=>{
    const file=await makeDocument(type,"Note",sample,true,sample);
    const bytes=Buffer.from(await file.arrayBuffer());
    if(type==="pdf") assert.equal(bytes.toString("ascii",0,5),"%PDF-");
    if(type==="docx") assert.ok(bytes.includes("word/document.xml"));
    if(type==="txt") assert.equal(bytes.toString(),"Heading\n\nA bold idea.\n\n• Example");
    if(type==="md") assert.equal(bytes.toString(),sample);
  });
}

const fs = require('node:fs');

const [source, destination] = process.argv.slice(2);
const packageData = fs.readFileSync(source);
if (packageData.subarray(0, 6).toString('ascii') !== 'capack' || packageData.readBigUInt64LE(6) !== 2n) {
    throw new Error('Expected a version 2 Halo Wars 2 data package');
}

const totalEntries = Number(packageData.readBigUInt64LE(14));
if (!Number.isSafeInteger(totalEntries) || totalEntries < 1 || totalEntries > 10_000) {
    throw new Error('Invalid package entry count');
}

let offset = 22;
for (let entry = 0; entry < totalEntries; entry += 1) {
    const length = Number(packageData.readBigUInt64LE(offset));
    offset += 8;
    if (!Number.isSafeInteger(length) || length < 2 || length > 1024 || offset + length + 16 > packageData.length) {
        throw new Error('Invalid package path length');
    }
    const end = offset + length;
    const entryPath = packageData.toString('utf8', offset, end).replaceAll('\\', '/');
    // TriggerScripts use the native backslash paths found in community packages.
    const usesNativePath = /^\/data\/(?:(modded|textures)\/tech4|db\/triggerscripts)\//i.test(entryPath);
    if (!usesNativePath) {
        for (let byte = offset; byte < end; byte += 1) {
            if (packageData[byte] === 0x5c) {
                packageData[byte] = 0x2f;
            }
        }
    }
    offset = end + 16;
}

fs.writeFileSync(destination, packageData, {flag: 'wx'});

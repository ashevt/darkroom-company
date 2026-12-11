// This trusted build receives no product code. Only the receipt in dist/ is served.
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import postgres from 'postgres';
import {rootCertificates} from 'node:tls';

let connection;
try {
  const config = JSON.parse(await readFile('operation.json', 'utf8'));
  const expectedRef = config.project_ref;
  if (!/^[a-z0-9]{20}$/.test(expectedRef) || process.env.NEXT_PUBLIC_SUPABASE_URL !== 'https://' + expectedRef + '.supabase.co') throw Error('project scope');
  const dsn = new URL(process.env.POSTGRES_URL_NON_POOLING);
  const user = decodeURIComponent(dsn.username);
  const direct = dsn.hostname === 'db.' + expectedRef + '.supabase.co' && user === 'postgres';
  const pool = /^[a-z0-9-]+\.pooler\.supabase\.com$/.test(dsn.hostname) && user === 'postgres.' + expectedRef;
  if ((!direct && !pool) || !['postgresql:', 'postgres:'].includes(dsn.protocol) || !['', '5432'].includes(dsn.port) || dsn.pathname !== '/postgres') throw Error('database scope');
  const migration = await readFile('storage.sql', 'utf8');
  const query = await readFile('verify.sql', 'utf8');
  if (createHash('sha256').update(migration).digest('hex') !== config.schema_sha256) throw Error('schema digest');
  connection = postgres({
    host: dsn.hostname, port: 5432, username: user, password: decodeURIComponent(dsn.password),
    database: 'postgres', ssl: {rejectUnauthorized:true,servername:dsn.hostname,ca:[...rootCertificates,await readFile('supabase-root-2021.crt','utf8')]}, max: 1, connect_timeout: 10, idle_timeout: 5, onnotice: () => {}
  });
  await connection.begin(async (tx) => {
    await tx.unsafe(migration).simple();
    const [row] = await tx.unsafe(query);
    if (row?.ready !== true) throw Error('schema verification');
  });
  await mkdir('dist', {recursive: true});
  await writeFile('dist/storage-receipt.json', JSON.stringify({...config, status: 'ready', bucket: 'user-documents'}));
  await writeFile('dist/index.html', 'Storage policy verified.');
  console.log('Verified the product storage policy.');
} catch (error) {
  // Log only a bounded diagnostic; never emit driver errors, SQL or environment.
  const safe = ['ENOTFOUND','ETIMEDOUT','ECONNREFUSED','ENETUNREACH','SELF_SIGNED_CERT_IN_CHAIN','UNABLE_TO_VERIFY_LEAF_SIGNATURE','28P01','42501','42P01'];
  console.error('Storage reconciliation failed (' + (safe.includes(error.code) ? error.code : 'unconfirmed') + ').');
  process.exitCode = 1;
} finally {
  if (connection) await connection.end({timeout: 2});
}

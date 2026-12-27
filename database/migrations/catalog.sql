SELECT 'relation', relname, relkind::text, relrowsecurity::text, relispartition::text
FROM pg_class WHERE relnamespace='public'::regnamespace AND relname <> 'alembic_version'
AND relkind NOT IN ('i','I')
UNION ALL
SELECT 'column', c.relname, a.attname, format_type(a.atttypid,a.atttypmod),
 concat_ws('|',a.attnotnull,a.attidentity,a.attgenerated,pg_get_expr(d.adbin,d.adrelid),a.attcollation::regcollation)
FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
WHERE c.relnamespace='public'::regnamespace AND c.relkind IN ('r','p')
AND c.relname <> 'alembic_version' AND a.attnum>0 AND NOT a.attisdropped
UNION ALL
SELECT 'constraint',conrelid::regclass::text,conname,pg_get_constraintdef(oid),convalidated::text
FROM pg_constraint WHERE connamespace='public'::regnamespace AND conrelid <> coalesce(to_regclass('public.alembic_version')::oid,0)
UNION ALL
SELECT 'index',indrelid::regclass::text,indexrelid::regclass::text,pg_get_indexdef(indexrelid),indisvalid::text
FROM pg_index JOIN pg_class ON oid=indrelid WHERE relnamespace='public'::regnamespace AND relname <> 'alembic_version'
UNION ALL
SELECT 'sequence',seqrelid::regclass::text,seqtypid::regtype::text,concat_ws('|',seqstart,seqincrement,seqmin,seqmax,seqcache,seqcycle),
 (SELECT concat_ws('.',refobjid::regclass,refobjsubid) FROM pg_depend WHERE classid='pg_class'::regclass AND objid=seqrelid AND deptype='a')
FROM pg_sequence JOIN pg_class ON oid=seqrelid WHERE relnamespace='public'::regnamespace
UNION ALL
SELECT 'trigger',tgrelid::regclass::text,tgname,pg_get_triggerdef(pg_trigger.oid),tgenabled::text
FROM pg_trigger JOIN pg_class ON pg_class.oid=tgrelid WHERE relnamespace='public'::regnamespace AND NOT tgisinternal

-- Review matching published or draft posts first. This file is intentionally
-- not run automatically because it updates content in the posts table.
SELECT id, slug, title, excerpt, left(body, 500) AS body_preview
FROM posts
WHERE title ILIKE '%WebAiAuto%'
   OR excerpt ILIKE '%WebAiAuto%'
   OR body ILIKE '%WebAiAuto%'
ORDER BY updated_at DESC;

-- Run only after reviewing the rows returned above.
BEGIN;
UPDATE posts
SET title = replace(title, 'WebAiAuto', 'C9Studio'),
    excerpt = replace(excerpt, 'WebAiAuto', 'C9Studio'),
    body = replace(body, 'WebAiAuto', 'C9Studio')
WHERE title LIKE '%WebAiAuto%'
   OR excerpt LIKE '%WebAiAuto%'
   OR body LIKE '%WebAiAuto%';
COMMIT;

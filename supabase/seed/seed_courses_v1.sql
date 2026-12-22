-- seed_courses_v1.sql
-- Seed structured course truth verbatim from data/knowledge_base/courses/*.md & site_inventory.json.
-- Tuition fees (approved_fee_inr) and batch start dates (next_batch_date) are intentionally NULL
-- because linkcode.in does NOT publish them publicly. Never fabricate numbers here.

insert into public.courses (
    course_id, card_id, title, duration_text, learning_modes, source_url, syllabus_pdf_url, approved_fee_inr, next_batch_date, is_active
)
values
    ('aws_cloud_infrastructure', 'course_aws_cloud_infrastructure', 'AWS Cloud Infrastructure / AWS Cloud Computing', '4-6 Months (real-time projects, teaching, and practical sessions)', 'Online or in-person classes', 'https://www.linkcode.in/courses/aws-cloud-infrastructure', 'https://linkcode-website.s3.ap-south-1.amazonaws.com/courses/syllabus/1796814590787_rx2iec.pdf', null, null, true),
    ('cyber_security', 'course_cyber_security', 'Cyber Security', null, null, 'https://www.linkcode.in/courses/cyber-security', null, null, null, true),
    ('data_analytics', 'course_data_analytics', 'Data Analytics', '4-6 Months (real-time projects, teaching, and practical sessions)', 'Online or offline/in-person classes', 'https://www.linkcode.in/courses/data-analytics', null, null, null, true),
    ('data_science', 'course_data_science', 'Data Science', '4-6 Months (real-time projects, teaching, and practical sessions)', 'Online or classroom/in-person training', 'https://www.linkcode.in/courses/data-science', 'https://linkcode-website.s3.ap-south-1.amazonaws.com/courses/syllabus/1796807476990_ts5m8o.pdf', null, null, true),
    ('data_structure_algorithm', 'course_data_structure_algorithm', 'Data Structures & Algorithms (DSA)', '4-6 Months (includes real-time projects with practical sessions)', 'Online or in-person classes', 'https://www.linkcode.in/courses/data-structure-algorithm', null, null, null, true),
    ('devops_development', 'course_devops_development', 'DevOps Development', '4-6 Months (real-time projects, teaching, and practical sessions)', 'Online or in-person/classroom classes', 'https://www.linkcode.in/courses/devops-development', 'https://linkcode-website.s3.ap-south-1.amazonaws.com/courses/syllabus/1796807631661_pheptn.pdf', null, null, true),
    ('digital_marketing', 'course_digital_marketing', 'Digital Marketing', '3-5 Months (includes practical projects, campaign simulations, and certifications)', 'Online or offline classes', 'https://www.linkcode.in/courses/digital-marketing', null, null, null, true),
    ('gen_ai', 'course_gen_ai', 'Generative AI (Gen AI)', '4-6 Months (includes real-time projects with practical sessions)', 'Online or in-person classes', 'https://www.linkcode.in/courses/gen-ai', 'https://linkcode-website.s3.ap-south-1.amazonaws.com/courses/syllabus/1796814538459_ic6n04.pdf', null, null, true),
    ('java_fullstack_development', 'course_java_fullstack', 'Java Full Stack Development', '4-6 Months (includes real-time projects, teaching, and practical sessions)', 'Online or in-person classes', 'https://www.linkcode.in/courses/java-fullstack-development', null, null, null, true),
    ('mean_mern_stack_development', 'course_mean_mern_stack', 'MEAN / MERN Stack Development', '4-6 Months (real-time projects, teaching, and practical sessions)', 'Online or in-person training options', 'https://www.linkcode.in/courses/mean-mern-stack-development', 'https://linkcode-website.s3.ap-south-1.amazonaws.com/courses/syllabus/1796814560014_fc51f2.pdf', null, null, true),
    ('mobile_app_development', 'course_mobile_app_development', 'Mobile App Development (Android, iOS, Flutter & React Native)', '4-6 Months (real-time projects, teaching, and practical sessions)', 'Online or in-person classes', 'https://www.linkcode.in/courses/mobile-app-development', null, null, null, true),
    ('python_fullstack_development', 'course_python_fullstack', 'Python Full Stack Development', '4-6 Months (includes real-time projects with practical sessions)', 'Online or offline/in-person classes', 'https://www.linkcode.in/courses/python-fullstack-development', null, null, null, true)
on conflict (course_id) do update set
    card_id          = excluded.card_id,
    title            = excluded.title,
    duration_text    = excluded.duration_text,
    learning_modes   = excluded.learning_modes,
    source_url       = excluded.source_url,
    syllabus_pdf_url = excluded.syllabus_pdf_url,
    is_active        = excluded.is_active,
    updated_at       = now();

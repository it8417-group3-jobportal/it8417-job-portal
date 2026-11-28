-- =====================================================================================
-- IT8417 Job Portal - CRUD examples on both operational schemas
-- Everything runs inside ONE transaction that ends with ROLLBACK, so the sample data is
-- left unchanged. Run the statements one by one in the SQL Editor to see each result.
-- (The dashboard does the same operations for real through app/operational.py.)
-- =====================================================================================
begin;

-- CREATE (agency_platform): a new candidate and an application to job 1 ----------------
insert into agency_platform.candidate (first_name, last_name, email, phone, city, country,
                                       years_experience, education_level, resume_summary)
values ('Test', 'Candidate', 'test.candidate@example.com', '+973 3000 0000', 'Manama', 'Bahrain',
        3, 'Bachelor''s degree', 'Data analyst with 3 years of experience in SQL, Python and Power BI.')
returning candidate_id, email, registered_at;

insert into agency_platform.application (candidate_id, job_id, source_channel, expected_salary)
values ((select candidate_id from agency_platform.candidate where email = 'test.candidate@example.com'),
        1, 'Company website', 950)
returning application_id, status, applied_at;

-- READ: the new application with its job and company (3-table join) ------------------
select a.application_id, c.first_name || ' ' || c.last_name as candidate, j.title, co.company_name, a.status
from agency_platform.application a
join agency_platform.candidate c on c.candidate_id = a.candidate_id
join agency_platform.job_posting j on j.job_id = a.job_id
join agency_platform.company co on co.company_id = j.company_id
where c.email = 'test.candidate@example.com';

-- UPDATE: move the application to the interview stage and book the interview ---------
update agency_platform.application
set status = 'interview', last_updated = now()
where candidate_id = (select candidate_id from agency_platform.candidate where email = 'test.candidate@example.com')
returning application_id, status, last_updated;

insert into agency_platform.interview (application_id, interview_round, interview_type, scheduled_at, interviewer)
select application_id, 1, 'video', now() + interval '3 days', 'Sara Mahdi'
from agency_platform.application
where candidate_id = (select candidate_id from agency_platform.candidate where email = 'test.candidate@example.com')
returning interview_id, scheduled_at;

-- DELETE: the candidate withdraws; deleting the application also deletes its interview
-- (ON DELETE CASCADE on interview.application_id)
delete from agency_platform.application
where candidate_id = (select candidate_id from agency_platform.candidate where email = 'test.candidate@example.com')
returning application_id;

-- CREATE / UPDATE / DELETE on the partner board (text keys, one free-text stage) ------
insert into partner_board.submission (applicant_ref, vacancy_code, source_code, stage)
values ('PBA-00001', 'VAC-1001', 'PB-WEB', 'Applied')
returning submission_id, submitted_on, stage;

update partner_board.submission
set stage = 'Interview - 1st round', stage_updated_on = now()
where applicant_ref = 'PBA-00001' and vacancy_code = 'VAC-1001' and stage = 'Applied'
returning submission_id, stage;

delete from partner_board.submission
where applicant_ref = 'PBA-00001' and vacancy_code = 'VAC-1001' and stage = 'Interview - 1st round'
returning submission_id;

rollback;   -- undo every change above

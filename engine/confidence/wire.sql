SELECT current_setting('data_directory') AS lab_socket_dir \gset
\setenv PGHOST :lab_socket_dir
\setenv PGPORT :PORT
\setenv PGUSER :USER
\setenv PGDATABASE :DBNAME
\set wire_result `"$HOME/lab/conf/wire"`
\if :SHELL_ERROR
 SELECT 1/0;
\endif
\echo STEP wire
\echo :wire_result

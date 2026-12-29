SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: ar_internal_metadata; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ar_internal_metadata (
    key character varying NOT NULL,
    value character varying,
    created_at timestamp(6) with time zone NOT NULL,
    updated_at timestamp(6) with time zone NOT NULL
);


--
-- Name: calls; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.calls (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    run_id uuid NOT NULL,
    agent_id character varying NOT NULL,
    framework character varying DEFAULT ''::character varying NOT NULL,
    framework_version character varying DEFAULT ''::character varying NOT NULL,
    model character varying DEFAULT ''::character varying NOT NULL,
    status character varying NOT NULL,
    error text DEFAULT ''::text NOT NULL,
    answer text DEFAULT ''::text NOT NULL,
    prompt_tokens integer DEFAULT 0 NOT NULL,
    completion_tokens integer DEFAULT 0 NOT NULL,
    model_calls integer DEFAULT 0 NOT NULL,
    queue_ms bigint DEFAULT 0 NOT NULL,
    first_token_ms bigint DEFAULT 0 NOT NULL,
    latency_ms bigint DEFAULT 0 NOT NULL,
    notes jsonb DEFAULT '{}'::jsonb NOT NULL,
    started_at timestamp(6) with time zone NOT NULL,
    created_at timestamp(6) with time zone DEFAULT now() NOT NULL
);


--
-- Name: passages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.passages (
    id bigint NOT NULL,
    call_id uuid NOT NULL,
    rank integer NOT NULL,
    doc_id character varying NOT NULL,
    chunk_id character varying NOT NULL,
    score double precision NOT NULL
);


--
-- Name: passages_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.passages_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: passages_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.passages_id_seq OWNED BY public.passages.id;


--
-- Name: runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.runs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    kind character varying NOT NULL,
    label character varying DEFAULT ''::character varying NOT NULL,
    question text NOT NULL,
    question_ref character varying DEFAULT ''::character varying NOT NULL,
    created_at timestamp(6) with time zone DEFAULT now() NOT NULL,
    CONSTRAINT runs_kind_known CHECK (((kind)::text = ANY ((ARRAY['ask'::character varying, 'compare'::character varying])::text[])))
);


--
-- Name: schema_migrations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.schema_migrations (
    version character varying NOT NULL
);


--
-- Name: verdicts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.verdicts (
    id bigint NOT NULL,
    call_id uuid NOT NULL,
    reviewer character varying NOT NULL,
    rating character varying NOT NULL,
    comment text DEFAULT ''::text NOT NULL,
    created_at timestamp(6) with time zone NOT NULL,
    updated_at timestamp(6) with time zone NOT NULL,
    CONSTRAINT verdicts_rating_known CHECK (((rating)::text = ANY ((ARRAY['correct'::character varying, 'partly_correct'::character varying, 'incorrect'::character varying])::text[])))
);


--
-- Name: verdicts_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.verdicts_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: verdicts_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.verdicts_id_seq OWNED BY public.verdicts.id;


--
-- Name: passages id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.passages ALTER COLUMN id SET DEFAULT nextval('public.passages_id_seq'::regclass);


--
-- Name: verdicts id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.verdicts ALTER COLUMN id SET DEFAULT nextval('public.verdicts_id_seq'::regclass);


--
-- Name: ar_internal_metadata ar_internal_metadata_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ar_internal_metadata
    ADD CONSTRAINT ar_internal_metadata_pkey PRIMARY KEY (key);


--
-- Name: calls calls_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calls
    ADD CONSTRAINT calls_pkey PRIMARY KEY (id);


--
-- Name: passages passages_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.passages
    ADD CONSTRAINT passages_pkey PRIMARY KEY (id);


--
-- Name: runs runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.runs
    ADD CONSTRAINT runs_pkey PRIMARY KEY (id);


--
-- Name: schema_migrations schema_migrations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.schema_migrations
    ADD CONSTRAINT schema_migrations_pkey PRIMARY KEY (version);


--
-- Name: verdicts verdicts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.verdicts
    ADD CONSTRAINT verdicts_pkey PRIMARY KEY (id);


--
-- Name: index_calls_on_agent_id_and_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_calls_on_agent_id_and_created_at ON public.calls USING btree (agent_id, created_at);


--
-- Name: index_calls_on_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_calls_on_run_id ON public.calls USING btree (run_id);


--
-- Name: index_passages_on_call_id_and_rank; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_passages_on_call_id_and_rank ON public.passages USING btree (call_id, rank);


--
-- Name: index_runs_on_created_at_and_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_runs_on_created_at_and_id ON public.runs USING btree (created_at DESC, id DESC);


--
-- Name: index_runs_on_label_and_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_runs_on_label_and_created_at ON public.runs USING btree (label, created_at);


--
-- Name: index_verdicts_on_call_id_and_reviewer; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_verdicts_on_call_id_and_reviewer ON public.verdicts USING btree (call_id, reviewer);


--
-- Name: passages fk_rails_0551ce0900; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.passages
    ADD CONSTRAINT fk_rails_0551ce0900 FOREIGN KEY (call_id) REFERENCES public.calls(id) ON DELETE CASCADE;


--
-- Name: verdicts fk_rails_2a6b5c3659; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.verdicts
    ADD CONSTRAINT fk_rails_2a6b5c3659 FOREIGN KEY (call_id) REFERENCES public.calls(id) ON DELETE CASCADE;


--
-- Name: calls fk_rails_e45ec5730f; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calls
    ADD CONSTRAINT fk_rails_e45ec5730f FOREIGN KEY (run_id) REFERENCES public.runs(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

SET search_path TO "$user", public;

INSERT INTO "schema_migrations" (version) VALUES
('20261229140300'),
('20261229140200'),
('20261229140100'),
('20261229140000');


FROM condaforge/miniforge3

RUN conda config --add channels bioconda && \
    conda config --add channels conda-forge && \
    conda install python>=3.14.10 taxonkit

ADD . /app
WORKDIR /app
RUN pip install .

CMD ["classify run-reclassification"]
